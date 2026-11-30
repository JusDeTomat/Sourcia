"""Accès à la fenêtre, protection de l'hôte, import depuis le disque."""

import time

from fastapi.testclient import TestClient

from app.main import app

from .conftest import BASE, H


def test_launch_token():
    c = TestClient(app, base_url=BASE)
    assert c.get("/api/app").status_code == 401
    assert c.get("/api/open?token=mauvais").status_code == 401
    assert c.get("/api/open?token=jeton-de-test", follow_redirects=False).status_code == 303
    assert c.get("/api/app").json()["company_name"]


def test_foreign_host_rejected(admin):
    other = TestClient(app, base_url="http://attaquant.example")
    other.cookies = admin.cookies
    assert other.get("/api/app").status_code == 403


def test_import_folder(admin, tmp_path):
    folder = tmp_path / "Procédures"
    (folder / "sous-dossier").mkdir(parents=True)
    (folder / "accueil.md").write_text("# Accueil\n\nLe badge d'accès se retire à l'accueil le premier jour.")
    (folder / "sous-dossier" / "note.txt").write_text("Le parking visiteurs est au niveau -1.")
    (folder / "image.png").write_bytes(b"x")
    (folder / ".cache").write_text("caché")
    r = admin.post("/api/documents/import", json={"paths": [str(folder)]}, headers=H)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["created"]) == ["accueil.md", "note.txt"]
    assert r.json()["skipped"] == ["image.png"]
    for _ in range(50):
        docs = {d["path"]: d for d in admin.get("/api/documents").json()["documents"]}
        if docs.get("Procédures/sous-dossier/note.txt", {}).get("status") == "ready":
            break
        time.sleep(0.1)
    assert docs["Procédures/accueil.md"]["status"] == "ready"
    r = admin.post("/api/documents/import", json={"paths": [str(folder)]}, headers=H)
    assert sorted(r.json()["unchanged"]) == ["accueil.md", "note.txt"]
