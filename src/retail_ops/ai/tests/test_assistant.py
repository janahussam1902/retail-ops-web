import json

import httpx
import pytest

from retail_ops.ai.api import client as gemini_dependency
from retail_ops.ai.gemini import GeminiClient
from retail_ops.app import app
from retail_ops.core.config import get_settings


@pytest.fixture()
def gemini(monkeypatch):
    """A fake Gemini that answers with the queued replies and records what it was sent."""
    monkeypatch.setenv("RETAIL_OPS_GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()
    sent: list[dict] = []
    replies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-key"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": replies.pop(0)}}]})

    app.dependency_overrides[gemini_dependency] = lambda: GeminiClient(httpx.MockTransport(handler))
    yield sent, replies
    app.dependency_overrides.pop(gemini_dependency, None)
    get_settings.cache_clear()


def test_status_without_a_key(client, viewer_headers):
    assert client.get("/api/v1/ai/status", headers=viewer_headers).json()["configured"] is False


def test_chat_without_a_key_says_so(client, viewer_headers):
    response = client.post("/api/v1/ai/chat", json={"message": "hi"}, headers=viewer_headers)
    assert response.status_code == 503
    assert response.json()["error"] == "ai_not_configured"


def test_chat_runs_tools_and_returns_screen_actions(client, viewer_headers, gemini, seeded):
    sent, replies = gemini
    replies += [
        [{"functionCall": {"name": "find_products", "args": {"query": "watr"}}}],
        [{"functionCall": {"name": "open_page", "args": {"page": "products", "search": "Water"}}}],
        [{"text": "Water 1.5 L costs EGP 5."}],
    ]
    response = client.post(
        "/api/v1/ai/chat", json={"message": "price of watr?", "lang": "en"}, headers=viewer_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["text"] == "Water 1.5 L costs EGP 5."
    assert body["actions"] == [{"type": "navigate", "page": "products", "params": {"search": "Water"}}]
    assert body["blocks"][0]["rows"][0][0] == "Water 1.5 L"
    tool_reply = sent[1]["contents"][-1]["parts"][0]["functionResponse"]
    assert tool_reply["response"]["products"][0]["price"] == 5.0
    assert "functionDeclarations" in sent[0]["tools"][0]


def test_recommend_returns_ranked_actions(client, viewer_headers, gemini, seeded):
    _, replies = gemini
    replies.append(
        [{"text": json.dumps([{"kind": "stock", "title": "Reorder water", "why": "x", "action": "y", "impact_egp": 120.5, "confidence": 0.8, "page": "purchases"}])}]
    )
    day = "2026-12-20"
    response = client.post(
        "/api/v1/ai/recommend", json={"from": day, "to": day, "lang": "en", "local": []}, headers=viewer_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()[0] == {
        "id": "ai-0", "kind": "stock", "title": "Reorder water", "why": "x", "action": "y",
        "impact": 12050, "confidence": 0.8, "priority": 100, "link": {"page": "purchases"},
    }
