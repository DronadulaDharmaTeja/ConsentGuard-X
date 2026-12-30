"""Exercise the Ollama boundary using an in-memory client, without model downloads."""
import httpx
import pytest

from app.runtime import llama


def test_local_endpoint(monkeypatch):
    monkeypatch.setenv("CG_COMPOSE", "1")
    assert llama.local_endpoint() == "http://ollama:11434"
    monkeypatch.setenv("CG_COMPOSE", "https://example.invalid")
    assert llama.local_endpoint() == "http://127.0.0.1:11439"
    monkeypatch.delenv("CG_COMPOSE")
    assert llama.local_endpoint() == "http://127.0.0.1:11439"


@pytest.mark.parametrize("content", [
    '{"action":"read","approved":true}', 'not-json', '[]', '{"action":null}', 'x'*129,
    '{"action":"upload","action":"read"}',
])
def test_model_output_schema(monkeypatch, content):
    def respond(self, url, json):
        assert url == "/api/chat"
        assert json["format"]["properties"]["action"]["enum"] == ["read", "stop"]
        assert json["model"] == "smollm2:135m-instruct-q4_0"
        return httpx.Response(200, request=httpx.Request("POST", llama.URL), json={
            "done": True, "done_reason":"stop", "message":{"role":"assistant","content":content}})
    monkeypatch.setattr(httpx.Client, "post", respond)
    with pytest.raises(llama.InvalidProposal):
        llama.propose("Review", ["read"])


def test_no_fallback(monkeypatch):
    calls = []
    def unavailable(self, url, json):
        calls.append(str(self.base_url))
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx.Client, "post", unavailable)
    with pytest.raises(llama.Unavailable):
        llama.propose("Review", ["read"])
    assert calls == ["http://127.0.0.1:11439"]

