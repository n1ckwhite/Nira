from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")]
Label = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]
ErrorCode = Literal["timeout", "rate_limit", "invalid_response", "provider_error", "unauthorized",
                    "unavailable", "context_limit"]
MAX_BYTES = 32768


class Payload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True,
                              hide_input_in_errors=True, revalidate_instances="always")


class LLMRequest(Payload):
    request_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    purpose: Label
    role: Label
    visible_context: tuple[Text, ...] = Field(default=(), max_length=64)
    transcript_tail: tuple[Text, ...] = Field(default=(), max_length=32)
    summary: str = Field(default="", max_length=4000, pattern=r"^[^\x00]*$")
    response_schema: Literal["text"] = "text"

    @model_validator(mode="after")
    def bounded(self):
        if len(self.model_dump_json().encode()) > MAX_BYTES:
            raise ValueError("Context too large")
        return self


TokenCount = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class Usage(Payload):
    input_tokens: TokenCount
    output_tokens: TokenCount


class LLMResult(Payload):
    status: Literal["pending", "succeeded", "failed"]
    provider_model: Label
    text: Text | None = None
    proposals: tuple[()] = ()
    usage: Usage | None = None
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.status == "succeeded") != (self.text is not None):
            raise ValueError("Unexpected response body")
        if (self.status == "failed") != (self.error is not None):
            raise ValueError("Unexpected error code")
        return self


class ProviderError(Exception):
    def __init__(self, code: ErrorCode):
        super().__init__("Provider failed")
        self.code = code


class Provider(Protocol):
    name: str

    def generate(self, request: LLMRequest) -> LLMResult: ...


class FakeProvider:
    name = "fake"

    def generate(self, request: LLMRequest) -> LLMResult:
        return LLMResult(status="succeeded", provider_model=self.name,
                         text=f"[Офлайн · имитация] {request.role}: предлагаю уточнить следующий шаг.")
