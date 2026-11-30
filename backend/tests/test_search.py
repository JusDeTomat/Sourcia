"""Full-text search and question scopes on a folder or a document."""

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
    a, b = tmp_path / "Workshop", tmp_path / "Office"
    a.mkdir()
    b.mkdir()
    (a / "safety.txt").write_text("Wearing safety shoes is mandatory in the workshop.")
    (b / "hours.txt").write_text("The offices are open from 8 am to 6 pm. Ordinary shoes are fine.")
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

    r = admin.get("/api/search", params={"q": "safety shoes"}).json()
    names = [g["document"] for g in r["results"]]
    assert names[0] == "safety.txt" and "hours.txt" in names
    m = r["results"][0]["matches"][0]
    highlighted = [m["snippet"][a:b] for a, b in m["highlights"]]
    assert "shoes" in highlighted and "safety" in highlighted

    only_b = admin.get("/api/search", params={"q": "shoes", "folder_id": fb["id"]}).json()
    assert [g["document"] for g in only_b["results"]] == ["hours.txt"]
    assert admin.get("/api/search", params={"q": "x"}).json()["total"] == 0

    opts = admin.get("/api/scope-options").json()
    assert {"Workshop", "Office"} <= {f["name"] for f in opts["folders"]}

    # The same question, restricted to the Office folder, only cites it
    res = _ask(admin, "Are safety shoes mandatory?", {"folder_ids": [fb["id"]]})
    assert {c["document"] for c in res["done"]["citations"]} <= {"hours.txt"}
    res = _ask(admin, "What are the office opening hours?", {"folder_ids": [fa["id"]]})
    assert res["done"]["answered"] is False and "selected documents" in res["text"]
    conv = admin.get(f"/api/conversations/{res['meta']['conversation_id']}").json()
    assert conv["messages"][0]["scope"] == {"folder_ids": [fa["id"]], "document_ids": []}

    for f in (fa, fb):
        admin.delete(f"/api/folders/{f['id']}", headers=H)
