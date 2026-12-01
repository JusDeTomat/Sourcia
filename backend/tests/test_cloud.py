"""Cloud folders kept on the computer by the providers' apps."""

import sys
import time

import pytest

from app import cloud

from .conftest import H


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS folder layout")
def test_detect_cloud_folders(tmp_path):
    home = tmp_path
    (home / "Library/Mobile Documents/com~apple~CloudDocs").mkdir(parents=True)
    (home / "Library/CloudStorage/GoogleDrive-anne@durand.example/My Drive").mkdir(parents=True)
    (home / "Library/CloudStorage/GoogleDrive-anne@durand.example/.shortcut-targets-by-id").mkdir()
    (home / "Library/CloudStorage/OneDrive-Durand").mkdir(parents=True)
    (home / "Library/CloudStorage/Dropbox").mkdir(parents=True)
    (home / "Boxes").mkdir()  # not Box
    found = {(c.provider, c.label) for c in cloud.detect(home)}
    assert found == {
        ("icloud", "iCloud Drive"),
        ("google", "Google Drive (anne@durand.example · My Drive)"),
        ("onedrive", "OneDrive (Durand)"),
        ("dropbox", "Dropbox"),
    }
    gdrive = next(c for c in cloud.detect(home) if c.provider == "google")
    assert cloud.provider_of(gdrive.path / "Sales" / "2026", cloud.detect(home)).provider == "google"
    assert cloud.provider_of(home / "Documents", cloud.detect(home)) is None


def test_icloud_online_only_files(admin, tmp_path, monkeypatch):
    from app import sync

    requested = []
    monkeypatch.setattr(cloud, "request_download", lambda p: requested.append(p.name))
    root = tmp_path / "Shared"
    root.mkdir()
    (root / "rules.txt").write_text("Meeting rooms are booked in the calendar.")
    (root / ".offer.pdf.icloud").write_bytes(b"placeholder")  # online only, supported format
    (root / ".photo.jpg.icloud").write_bytes(b"placeholder")  # online only, unsupported format
    from .conftest import wait_scanned

    f = wait_scanned(admin, admin.post("/api/folders", json={"path": str(root)}, headers=H).json()["id"])
    assert f["documents"] == 1
    assert requested == [".offer.pdf.icloud"]
    listed = next(x for x in admin.get("/api/folders").json() if x["id"] == f["id"])
    assert listed["downloading"] == 1

    for _ in range(50):
        d = next(x for x in admin.get("/api/documents").json()["documents"] if x["folder_id"] == f["id"])
        if d["status"] == "ready":
            break
        time.sleep(0.1)
    # iCloud evicts the indexed file to save space: it stays in Sourcia.
    (root / "rules.txt").rename(root / ".rules.txt.icloud")
    assert sync.scan(f["id"]).removed == 0
    assert [x["name"] for x in admin.get("/api/documents").json()["documents"] if x["folder_id"] == f["id"]] == [
        "rules.txt"
    ]
    admin.delete(f"/api/folders/{f['id']}", headers=H)


def test_cloud_endpoint(admin):
    r = admin.get("/api/folders/cloud")
    assert r.status_code == 200 and isinstance(r.json(), list)
