from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from sqlite3 import Row
from typing import get_args

from pydantic import ValidationError

from app.db.connection import connect
from app.db.uow import unit_of_work

from . import repository as repo
from .provider import MAX_BYTES, ErrorCode, FakeProvider, LLMRequest, LLMResult, Provider, ProviderError


class RequestConflict(ValueError):
    """The ID already belongs to another request or provider."""


def saved(row):
    if row["status"] == "pending":
        return LLMResult(status="pending", provider_model=row["provider"])
    return LLMResult.model_validate_json(row["result_json"])


@dataclass(frozen=True)
class LLMService:
    path: Path
    provider: Provider = field(default_factory=FakeProvider, repr=False)
    max_bytes: int = MAX_BYTES

    def pending(self):
        with connect(self.path) as db:
            return repo.pending(db)

    def lookup(self, request_id: str) -> tuple[int, LLMResult]:
        with connect(self.path) as db:
            db.row_factory = Row
            row = repo.find(db, request_id)
            if not row:
                raise RequestConflict
            return row["attempt"], saved(row)

    def generate(self, request: LLMRequest) -> LLMResult:
        request = LLMRequest.model_validate(request)
        body = request.model_dump_json()
        digest = sha256(body.encode()).hexdigest()
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            row = repo.find(db, request.request_id)
            if row:
                if row["context_hash"] != digest or row["provider"] != self.provider.name:
                    raise RequestConflict
                return saved(row)
            repo.start(db, request.request_id, self.provider.name, digest, body)
        return self._run(request, 1)

    def retry(self, request_id: str, expected_attempt: int) -> LLMResult:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            row = repo.find(db, request_id)
            if not row or row["provider"] != self.provider.name:
                raise RequestConflict
            if row["status"] == "succeeded" or row["attempt"] != expected_attempt:
                return saved(row)
            request = LLMRequest.model_validate_json(row["request_json"])
            if request.request_id != request_id or sha256(row["request_json"].encode()).hexdigest() != row["context_hash"]:
                raise RequestConflict
            repo.restart(db, request_id)
        return self._run(request, expected_attempt + 1)

    def _run(self, request, attempt):
        # No open transaction while the adapter runs. Never persist exception details.
        if len(request.model_dump_json().encode()) > self.max_bytes:
            result = self._failure("context_limit")
        else:
            result = self._invoke(request)
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            if not repo.finish(db, request.request_id, attempt, result):
                # A manual retry superseded this attempt while it was running.
                return saved(repo.find(db, request.request_id))
        return result

    def _failure(self, code):
        return LLMResult(status="failed", provider_model=self.provider.name, error=code)

    def _invoke(self, request):
        try:
            result = LLMResult.model_validate(self.provider.generate(request))
            if result.status == "pending":
                return self._failure("invalid_response")
            return result
        except TimeoutError:
            return self._failure("timeout")
        except ProviderError as exc:
            return self._failure(exc.code if exc.code in get_args(ErrorCode) else "provider_error")
        except ValidationError:
            return self._failure("invalid_response")
        except Exception:
            return self._failure("provider_error")
