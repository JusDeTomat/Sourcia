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
    # Back to search mode
    admin.put("/api/settings", json=body | {"llm_base_url": "", "llm_api_key": ""}, headers=H)
    (s.data_dir / "settings.json").unlink()
