import json

from app.config import get_settings
from app.routers.settings import apply_saved_settings

from .conftest import H


def test_settings_roundtrip(admin, monkeypatch):
    s = get_settings()
    for key in ("company_name", "llm_base_url", "llm_model", "embedding_model", "llm_api_key"):
        monkeypatch.setattr(s, key, getattr(s, key))

    body = {
        "company_name": "Durand Workshop",
        "llm_base_url": "https://api.mistral.ai/v1/",
        "llm_model": "mistral-small-latest",
        "embedding_model": "",
        "llm_api_key": "secret-key",
    }
    r = admin.put("/api/settings", json=body, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["has_api_key"] and r.json()["llm_base_url"] == "https://api.mistral.ai/v1"
    assert "secret-key" not in admin.get("/api/settings").text
    assert admin.get("/api/app").json()["company_name"] == "Durand Workshop"

    saved = json.loads((s.data_dir / "settings.json").read_text())
    assert saved["llm_api_key"] and "secret-key" not in saved["llm_api_key"]  # encrypted on disk

    # Key unchanged when not sent back, reloaded correctly at startup
    admin.put("/api/settings", json=body | {"llm_api_key": None}, headers=H)
    s.llm_api_key = ""
    apply_saved_settings()
    assert s.llm_api_key == "secret-key"

    assert admin.put("/api/settings", json=body | {"llm_base_url": "ftp://x"}, headers=H).status_code == 400
    # Another address without a new key: the key is not sent there (it could be a server collecting keys).
    other = admin.put(
        "/api/settings", json=body | {"llm_base_url": "https://elsewhere.example/v1", "llm_api_key": None}, headers=H
    )
    assert not other.json()["has_api_key"] and s.llm_api_key == ""
    # Back to search mode
    admin.put("/api/settings", json=body | {"llm_base_url": "", "llm_api_key": ""}, headers=H)
    (s.data_dir / "settings.json").unlink()


def test_ollama_models_are_picked():
    from app.routers.settings import CHAT_MODELS, EMBEDDING_MODELS, _pick

    installed = ["bge-m3:latest", "llama3.2:latest", "qwen2.5:7b"]
    assert _pick(installed, CHAT_MODELS) == "qwen2.5:7b"
    assert _pick(installed, EMBEDDING_MODELS) == "bge-m3:latest"
    assert _pick(["mistral:latest"], CHAT_MODELS) == "mistral:latest"
    assert _pick(["phi3:mini"], CHAT_MODELS) is None


def test_onboarding(admin):
    assert admin.get("/api/app").json()["onboarded"] is True  # documents already there: no assistant
    # "Show the welcome assistant" in Settings: shown again, even with documents, until completed or skipped.
    assert admin.post("/api/settings/onboarding", json={"done": False}, headers=H).json() == {"onboarded": False}
    assert admin.get("/api/app").json()["onboarded"] is False
    get_settings().welcome_again = False
    apply_saved_settings()  # kept after a restart
    assert admin.get("/api/app").json()["onboarded"] is False
    assert admin.post("/api/settings/onboarding", json={"done": True}, headers=H).json() == {"onboarded": True}
    assert admin.get("/api/app").json()["onboarded"] is True
    r = admin.get("/api/settings/ollama").json()
    assert "running" in r and r["suggested_chat"] == "qwen2.5:7b"
