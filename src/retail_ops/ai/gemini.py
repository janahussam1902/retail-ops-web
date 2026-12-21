import httpx

from ..core.config import get_settings
from ..core.errors import DomainError

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT = httpx.Timeout(45.0, connect=10.0)


class AiNotConfigured(DomainError):
    code = "ai_not_configured"
    status_code = 503


class AiUnavailable(DomainError):
    code = "ai_unavailable"
    status_code = 502


class GeminiClient:
    """The key stays on the server; browsers only ever talk to this API."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    @staticmethod
    def configured() -> bool:
        return bool(get_settings().gemini_api_key)

    @staticmethod
    def model() -> str:
        return get_settings().gemini_model

    def generate(
        self,
        contents: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        schema: dict | None = None,
        temperature: float = 0.4,
    ) -> dict:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise AiNotConfigured("set RETAIL_OPS_GEMINI_API_KEY to use the assistant")
        config: dict = {"temperature": temperature}
        if schema is not None:
            config |= {"responseMimeType": "application/json", "responseSchema": schema}
        body: dict = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
        try:
            with httpx.Client(timeout=TIMEOUT, transport=self.transport) as client:
                response = client.post(
                    f"{ENDPOINT}/{settings.gemini_model}:generateContent",
                    headers={"x-goog-api-key": settings.gemini_api_key},
                    json=body,
                )
        except httpx.HTTPError as exc:
            raise AiUnavailable(f"Gemini could not be reached: {exc}") from exc
        if response.status_code >= 400:
            raise AiUnavailable(f"Gemini answered {response.status_code}: {response.text[:300]}")
        candidates = response.json().get("candidates") or []
        content = (candidates[0] if candidates else {}).get("content") or {}
        if not content.get("parts"):
            raise AiUnavailable("Gemini returned no answer")
        return {"role": "model", "parts": content["parts"]}


def text_of(content: dict) -> str:
    return "".join(part.get("text", "") for part in content.get("parts", [])).strip()
