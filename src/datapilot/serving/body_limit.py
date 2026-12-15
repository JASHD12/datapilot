"""Bound the versioned API's JSON and multipart requests before parsing them."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class ServingBodyLimit:
    """The local workbench has separate CSV and document upload limits."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/v1/") or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        declared = request.headers.get("content-length")
        rejected = JSONResponse({"detail": "Request body too large."}, status_code=413)
        if declared and declared.isdecimal() and int(declared) > self.max_bytes:
            await rejected(scope, receive, send)
            return
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > self.max_bytes:
                await rejected(scope, receive, send)
                return
            body.extend(part)

        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
