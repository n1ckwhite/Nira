import secrets
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, HTTPException, Request


class FormError(HTTPException):
    """Reject malformed or untrusted submissions before domain validation."""


def is_partial(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


async def protected_form(request: Request) -> dict[str, str]:
    return await parse_form(request, 16)


async def parse_form(request: Request, max_fields: int | None, *, max_bytes: int = 65536) -> dict[str, str]:
    origin = request.headers.get("origin")
    if origin is not None and origin != str(request.base_url).rstrip("/"):
        raise FormError(403, "Недопустимый источник запроса")
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise FormError(415, "Ожидается HTML-форма")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            raise FormError(413, "Слишком большая форма")
        body.extend(chunk)
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=max_fields, errors="strict")
    except ValueError:
        raise FormError(422, "Некорректная форма") from None
    data = dict(pairs)
    if len(data) != len(pairs):
        raise FormError(422, "Повторяющиеся поля")
    if not secrets.compare_digest(data.pop("csrf", "").encode(), request.app.state.csrf.encode()):
        raise FormError(403, "Обновите страницу и повторите отправку")
    return data


FormData = Annotated[dict[str, str], Depends(protected_form)]
