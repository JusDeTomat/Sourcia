"""Window access, host protection, import from disk."""

import time

from fastapi.testclient import TestClient

from app.main import app

from .conftest import BASE, H


def test_launch_token():
    c = TestClient(app, base_url=BASE)
    assert c.get("/api/app").status_code == 401
    assert c.get("/api/open?token=mauvais").status_code == 401
    assert c.get("/api/open?token=jeton-de-test", follow_redirects=False).status_code == 303
    assert c.get("/api/app").json()["version"]


def test_foreign_host_rejected(admin):
    other = TestClient(app, base_url="http://attaquant.example")
    other.cookies = admin.cookies
    assert other.get("/api/app").status_code == 403


def test_import_folder(admin, tmp_path):
    folder = tmp_path / "Procedures"
    (folder / "subfolder").mkdir(parents=True)
    (folder / "welcome.md").write_text("# Welcome\n\nPick up your access badge at reception on your first day.")
    (folder / "subfolder" / "note.txt").write_text("Visitor parking is on level -1.")
    (folder / "image.png").write_bytes(b"x")
    (folder / ".cache").write_text("hidden")
    r = admin.post("/api/documents/import", json={"paths": [str(folder)]}, headers=H)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["created"]) == ["note.txt", "welcome.md"]
    assert r.json()["skipped"] == ["image.png"]
    for _ in range(50):
        docs = {d["path"]: d for d in admin.get("/api/documents").json()["documents"]}
        if all(
            docs.get(k, {}).get("status") == "ready" for k in ("Procedures/subfolder/note.txt", "Procedures/welcome.md")
        ):
            break
        time.sleep(0.1)
    assert docs["Procedures/welcome.md"]["status"] == "ready"
    r = admin.post("/api/documents/import", json={"paths": [str(folder)]}, headers=H)
    assert sorted(r.json()["unchanged"]) == ["note.txt", "welcome.md"]
