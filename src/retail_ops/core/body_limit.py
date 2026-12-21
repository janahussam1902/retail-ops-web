from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 262_144  # 256 KB
# spreadsheets and recorded speech are bigger than any JSON request
LARGE_BODY_BYTES = 5_242_880  # 5 MB
LARGE_BODY_PATHS = ("/api/v1/imports/", "/api/v1/ai/transcribe")


class BodyLimitMiddleware:
    """Refuse large bodies before they are parsed."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        limit = LARGE_BODY_BYTES if path.startswith(LARGE_BODY_PATHS) else MAX_BODY_BYTES
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > limit:
                response = JSONResponse(
                    {"error": "body_too_large", "message": "the request body is too large"},
                    status_code=413,
                )
                await response(scope, receive, send)
                return

        pending: list[Message] = [
            {"type": "http.request", "body": bytes(body), "more_body": False}
        ]

        async def replay() -> Message:
            return pending.pop() if pending else await receive()

        await self.app(scope, replay, send)
