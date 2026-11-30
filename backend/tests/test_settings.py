import json

from app.config import get_settings
from app.routers.settings import apply_saved_settings

from .conftest import H


def test_settings_roundtrip(admin, monkeypatch):
    s = get_settings()
    for key in ("company_name", "llm_base_url", "llm_model", "embedding_model", "llm_api_key"):
        monkeypatch.setattr(s, key, getattr(s, key))

    body = {"company_name": "Atelier Durand", "llm_base_url": "https://api.mistral.ai/v1/", "llm_model": "mistral-small-latest",
            "embedding_model": "", "llm_api_key": "cle-secrete"}
    r = admin.put("/api/settings", json=body, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["has_api_key"] and r.json()["llm_base_url"] == "https://api.mistral.ai/v1"
    assert "cle-secrete" not in admin.get("/api/settings").text
    assert admin.get("/api/setup").json()["company_name"] == "Atelier Durand"

    saved = json.loads((s.data_dir / "settings.json").read_text())
    assert saved["llm_api_key"] and "cle-secrete" not in saved["llm_api_key"]  # chiffrée sur le disque

    # Clé inchangée si non renvoyée, rechargée correctement au démarrage
    admin.put("/api/settings", json=body | {"llm_api_key": None}, headers=H)
    s.llm_api_key = ""
    apply_saved_settings()
    assert s.llm_api_key == "cle-secrete"

    assert admin.put("/api/settings", json=body | {"llm_base_url": "ftp://x"}, headers=H).status_code == 400
    # Retour au mode recherche
    admin.put("/api/settings", json=body | {"llm_base_url": "", "llm_api_key": ""}, headers=H)
    (s.data_dir / "settings.json").unlink()
