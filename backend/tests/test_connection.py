import httpx

from app.config import get_settings

from .conftest import H

OLLAMA_ERROR = {
    "error": {
        "message": "llama-server process has terminated: exit status 1\n"
        "error loading model: done_getting_tensors: wrong number of tensors; expected 585, got 363\n"
        "error loading model: done_getting_tensors: wrong number of tensors; expected 585, got 363"
    }
}


def test_local_model_that_does_not_start(admin, monkeypatch):
    """The connection test explains why Ollama cannot start a model instead of a bare error code."""
    s = get_settings()
    monkeypatch.setattr(s, "llm_base_url", "http://localhost:11434/v1")
    monkeypatch.setattr(s, "llm_model", "broken-model")
    monkeypatch.setattr(s, "embedding_model", "")
    real = httpx.AsyncClient

    def client(**kwargs):
        transport = httpx.MockTransport(lambda request: httpx.Response(500, json=OLLAMA_ERROR))
        return real(transport=transport, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    r = admin.post("/api/settings/test", headers=H)
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert "broken-model" in detail and "wrong number of tensors; expected 585, got 363" in detail
    assert "llama-server" not in detail
