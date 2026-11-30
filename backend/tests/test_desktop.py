"""Mode logiciel de bureau : connexion par jeton, protection de l'hôte, import depuis le disque."""

import time

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

from .conftest import H


@pytest.fixture
def desktop(admin, monkeypatch):
    monkeypatch.setattr(get_settings(), "desktop", True)
    monkeypatch.setattr(get_settings(), "desktop_token", "jeton-de-test")
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_token_login(desktop):
    assert desktop.get("/api/auth/me").status_code == 401
    assert desktop.get("/api/desktop/login?token=mauvais").status_code == 401
    r = desktop.get("/api/desktop/login?token=jeton-de-test", follow_redirects=False)
    assert r.status_code == 303
    assert desktop.get("/api/auth/me").json()["role"] == "admin"
    assert desktop.get("/api/setup").json() == desktop.get("/api/setup").json() | {"needs_setup": False, "desktop": True}


def test_foreign_host_rejected(desktop):
    other = TestClient(app, base_url="http://attaquant.example")
    assert other.get("/api/setup").status_code == 403


def test_import_local_folder(desktop, tmp_path):
    folder = tmp_path / "Procédures"
    (folder / "sous-dossier").mkdir(parents=True)
    (folder / "accueil.md").write_text("# Accueil\n\nLe badge d'accès se retire à l'accueil le premier jour.")
    (folder / "sous-dossier" / "note.txt").write_text("Le parking visiteurs est au niveau -1.")
    (folder / "image.png").write_bytes(b"x")
    (folder / ".cache").write_text("caché")
    desktop.get("/api/desktop/login?token=jeton-de-test")
    r = desktop.post("/api/documents/import-local", json={"paths": [str(folder)]}, headers=H)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["created"]) == ["accueil.md", "note.txt"]
    assert r.json()["skipped"] == ["image.png"]
    for _ in range(50):
        docs = {d["path"]: d for d in desktop.get("/api/documents").json()["documents"]}
        if docs.get("Procédures/sous-dossier/note.txt", {}).get("status") == "ready":
            break
        time.sleep(0.1)
    assert docs["Procédures/accueil.md"]["status"] == "ready"
    # Réimport identique : rien ne change
    r = desktop.post("/api/documents/import-local", json={"paths": [str(folder)]}, headers=H)
    assert sorted(r.json()["unchanged"]) == ["accueil.md", "note.txt"]


def test_desktop_routes_hidden_on_web(admin):
    assert admin.get("/api/desktop/login?token=x").status_code == 404
    assert admin.post("/api/documents/import-local", json={"paths": []}, headers=H).status_code == 404
