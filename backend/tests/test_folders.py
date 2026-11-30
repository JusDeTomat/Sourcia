"""Dossiers synchronisés : ajout, modification, suppression détectés automatiquement."""

import os
import time

from .conftest import H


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
    root = tmp_path / "Classeur partagé"
    (root / "RH").mkdir(parents=True)
    (root / "RH" / "mutuelle.txt").write_text("La mutuelle d'entreprise prend en charge 60 % de la cotisation.")
    (root / "~$brouillon.docx").write_bytes(b"x")  # fichier temporaire d'Office : ignoré
    (root / "photo.jpg").write_bytes(b"x")

    r = admin.post("/api/folders", json={"path": str(root)}, headers=H)
    assert r.status_code == 200, r.text
    folder = r.json()
    assert folder["documents"] == 1 and folder["name"] == "Classeur partagé"
    docs = _wait(admin, folder["id"], lambda d: d.get("mutuelle.txt", {}).get("status") == "ready")
    assert docs["mutuelle.txt"]["synced"] and docs["mutuelle.txt"]["path"] == "Classeur partagé/RH/mutuelle.txt"

    # Un sous-dossier ou le même dossier ne peut pas être ajouté deux fois
    assert admin.post("/api/folders", json={"path": str(root / "RH")}, headers=H).status_code == 409

    # Ajout + modification + suppression sur le disque
    (root / "tickets.md").write_text("# Tickets restaurant\n\nLes tickets restaurant valent 10 euros.")
    f = root / "RH" / "mutuelle.txt"
    f.write_text("La mutuelle d'entreprise prend en charge 75 % de la cotisation.")
    os.utime(f, (time.time() + 5, time.time() + 5))
    r = admin.post("/api/folders/sync", headers=H).json()
    assert (r["added"], r["updated"], r["removed"]) == (1, 1, 0)
    _wait(admin, folder["id"], lambda d: all(x["status"] == "ready" for x in d.values()) and len(d) == 2)

    from .test_app import _ask

    res = _ask(admin, "Quelle part de la mutuelle est prise en charge ?")
    assert "75 %" in res["text"] and "60 %" not in res["text"]

    # Un document synchronisé ne se supprime pas depuis DocPME
    doc_id = _docs(admin, folder["id"])["tickets.md"]["id"]
    assert admin.delete(f"/api/documents/{doc_id}", headers=H).status_code == 400

    (root / "tickets.md").unlink()
    assert admin.post("/api/folders/sync", headers=H).json()["removed"] == 1
    assert set(_docs(admin, folder["id"])) == {"mutuelle.txt"}

    # Arrêt du suivi : documents retirés, fichiers intacts
    assert admin.delete(f"/api/folders/{folder['id']}", headers=H).status_code == 200
    assert _docs(admin, folder["id"]) == {}
    assert f.exists()


def test_missing_folder_reported(admin, tmp_path):
    root = tmp_path / "Clé USB"
    root.mkdir()
    folder = admin.post("/api/folders", json={"path": str(root)}, headers=H).json()
    root.rmdir()
    listed = admin.post("/api/folders/sync", headers=H).json()["folders"]
    assert next(f for f in listed if f["id"] == folder["id"])["error"]
    admin.delete(f"/api/folders/{folder['id']}", headers=H)
