"""Synced folders: additions, changes and deletions are detected automatically."""

import os
import time

from .conftest import H, wait_scanned


def _docs(c, folder_id):
    return {d["name"]: d for d in c.get("/api/documents").json()["documents"] if d["folder_id"] == folder_id}


def _wait(c, folder_id, predicate):
    for _ in range(60):
        docs = _docs(c, folder_id)
        if predicate(docs):
            return docs
        time.sleep(0.1)
    raise AssertionError(docs)


def test_synced_folder_lifecycle(admin, tmp_path):
    root = tmp_path / "Shared drive"
    (root / "HR").mkdir(parents=True)
    (root / "HR" / "insurance.txt").write_text("The company health insurance covers 60 % of the premium.")
    (root / "~$draft.docx").write_bytes(b"x")  # Office temporary file: ignored
    (root / "photo.jpg").write_bytes(b"x")

    r = admin.post("/api/folders", json={"path": str(root)}, headers=H)
    assert r.status_code == 200, r.text
    folder = wait_scanned(admin, r.json()["id"])
    assert folder["documents"] == 1 and folder["name"] == "Shared drive"
    docs = _wait(admin, folder["id"], lambda d: d.get("insurance.txt", {}).get("status") == "ready")
    assert docs["insurance.txt"]["synced"] and docs["insurance.txt"]["path"] == "Shared drive/HR/insurance.txt"

    # A subfolder or the same folder cannot be added twice
    assert admin.post("/api/folders", json={"path": str(root / "HR")}, headers=H).status_code == 409

    # Addition + change + deletion on disk
    (root / "vouchers.md").write_text("# Meal vouchers\n\nMeal vouchers are worth 10 euros.")
    f = root / "HR" / "insurance.txt"
    f.write_text("The company health insurance covers 75 % of the premium.")
    os.utime(f, (time.time() + 5, time.time() + 5))
    r = admin.post("/api/folders/sync", headers=H).json()
    assert (r["added"], r["updated"], r["removed"]) == (1, 1, 0)
    _wait(admin, folder["id"], lambda d: all(x["status"] == "ready" for x in d.values()) and len(d) == 2)

    from .test_app import _ask

    res = _ask(admin, "How much of the health insurance premium is covered?")
    assert "75 %" in res["text"] and "60 %" not in res["text"]

    # A synced document cannot be deleted from Sourcia
    doc_id = _docs(admin, folder["id"])["vouchers.md"]["id"]
    assert admin.delete(f"/api/documents/{doc_id}", headers=H).status_code == 400

    (root / "vouchers.md").unlink()
    assert admin.post("/api/folders/sync", headers=H).json()["removed"] == 1
    assert set(_docs(admin, folder["id"])) == {"insurance.txt"}

    # Stop syncing: documents removed, files untouched
    assert admin.delete(f"/api/folders/{folder['id']}", headers=H).status_code == 200
    assert _docs(admin, folder["id"]) == {}
    assert f.exists()


def test_missing_folder_reported(admin, tmp_path):
    root = tmp_path / "USB drive"
    root.mkdir()
    folder = wait_scanned(admin, admin.post("/api/folders", json={"path": str(root)}, headers=H).json()["id"])
    root.rmdir()
    listed = admin.post("/api/folders/sync", headers=H).json()["folders"]
    assert next(f for f in listed if f["id"] == folder["id"])["error"]
    admin.delete(f"/api/folders/{folder['id']}", headers=H)
