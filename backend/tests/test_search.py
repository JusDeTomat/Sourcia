"""Recherche plein texte et filtre des questions sur un dossier ou un document."""

import json
import time

from .conftest import H


def _ask(c, question, scope=None):
    out = {"text": ""}
    with c.stream("POST", "/api/chat", json={"question": question, "scope": scope}, headers=H) as r:
        event = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "token":
                    out["text"] += data
                else:
                    out[event] = data
    return out


def _setup(c, tmp_path):
    a, b = tmp_path / "Atelier", tmp_path / "Bureau"
    a.mkdir()
    b.mkdir()
    (a / "securite.txt").write_text("Le port des chaussures de sécurité est obligatoire dans l'atelier.")
    (b / "horaires.txt").write_text("Les bureaux sont ouverts de 8 h à 18 h. Chaussures de ville acceptées.")
    fa = c.post("/api/folders", json={"path": str(a)}, headers=H).json()
    fb = c.post("/api/folders", json={"path": str(b)}, headers=H).json()
    for _ in range(60):
        docs = [d for d in c.get("/api/documents").json()["documents"] if d["folder_id"] in (fa["id"], fb["id"])]
        if len(docs) == 2 and all(d["status"] == "ready" for d in docs):
            break
        time.sleep(0.1)
    return fa, fb


def test_search_and_scope(admin, tmp_path):
    fa, fb = _setup(admin, tmp_path)

    r = admin.get("/api/search", params={"q": "chaussures sécurité"}).json()
    names = [g["document"] for g in r["results"]]
    assert names[0] == "securite.txt" and "horaires.txt" in names
    m = r["results"][0]["matches"][0]
    highlighted = [m["snippet"][a:b] for a, b in m["highlights"]]
    assert "chaussures" in highlighted and "sécurité" in highlighted

    only_b = admin.get("/api/search", params={"q": "chaussures", "folder_id": fb["id"]}).json()
    assert [g["document"] for g in only_b["results"]] == ["horaires.txt"]
    assert admin.get("/api/search", params={"q": "x"}).json()["total"] == 0

    opts = admin.get("/api/scope-options").json()
    assert {"Atelier", "Bureau"} <= {f["name"] for f in opts["folders"]}

    # La même question, limitée au dossier Bureau, ne cite que lui
    res = _ask(admin, "chaussures de sécurité obligatoires ?", {"folder_ids": [fb["id"]]})
    assert {c["document"] for c in res["done"]["citations"]} <= {"horaires.txt"}
    res = _ask(admin, "Quels sont les horaires des bureaux ?", {"folder_ids": [fa["id"]]})
    assert res["done"]["answered"] is False and "documents sélectionnés" in res["text"]
    conv = admin.get(f"/api/conversations/{res['meta']['conversation_id']}").json()
    assert conv["messages"][0]["scope"] == {"folder_ids": [fa["id"]], "document_ids": []}

    for f in (fa, fb):
        admin.delete(f"/api/folders/{f['id']}", headers=H)
