import io
import json
import time

import docx
import openpyxl
import pymupdf

from app.ingest.chunk import chunk, count_tokens
from app.ingest.extract import Block, extract
from app.search import tokenize

from .conftest import H


def _pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=11)
    return doc.tobytes()


def _docx() -> bytes:
    d = docx.Document()
    d.add_heading("Paid leave", level=1)
    d.add_paragraph("To request leave, fill in the form on the intranet at least 15 days in advance.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Prices"
    ws.append(["Code", "Product", "Price", "Delivery time"])
    ws.append(["GX-4410", "Pump range X", 1290, "10 working days"])
    ws.append(["GY-2001", "Pump range Y", 990, "3 weeks"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _wait_ready(client, n: int):
    for _ in range(100):
        docs = client.get("/api/documents").json()["documents"]
        if len(docs) >= n and all(d["status"] in ("ready", "error") for d in docs):
            return docs
        time.sleep(0.1)
    raise AssertionError(docs)


def _ask(client, question: str, conversation_id=None, scope=None) -> dict:
    events = {}
    tokens = ""
    body = {"question": question, "conversation_id": conversation_id, "scope": scope}
    with client.stream("POST", "/api/chat", json=body, headers=H) as r:
        assert r.status_code == 200
        event = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "token":
                    tokens += data
                else:
                    events[event] = data
    events["text"] = tokens
    return events


# --- Units ---------------------------------------------------------------------------


def test_tokenize_keeps_product_codes():
    toks = tokenize("What is the delivery time for reference GX-4410?")
    assert "gx-4410" in toks and "4410" in toks and "delivery" in toks and "the" not in toks


def test_chunk_sizes():
    blocks = [Block(f"Test sentence number {i}. " * 20, page=i // 3 + 1) for i in range(40)]
    passages = chunk(blocks)
    assert len(passages) > 3
    assert all(count_tokens(p.text) <= 900 for p in passages)
    assert passages[0].page == 1


def test_extract_formats():
    blocks, pages = extract(_pdf(["Page one: returns", "Page two: warranty"]), "pdf")
    assert pages == 2 and {b.page for b in blocks} == {1, 2}
    assert any("Paid leave" in (b.section or "") for b in extract(_docx(), "docx")[0])
    rows = extract(_xlsx(), "xlsx")[0]
    assert any("Code : GX-4410" in b.text and "10 working days" in b.text for b in rows)


# --- Full flow -------------------------------------------------------------------------


def test_csrf_header_required(admin):
    assert admin.post("/api/documents/import", json={"paths": []}).status_code == 403


def test_full_flow(admin):
    c = admin
    pdf = _pdf(
        [
            "Return procedure for a defective product.\n\nThe customer contacts after-sales service within 30 days. "
            "The technician opens a return ticket and sends a prepaid shipping label.",
            "Warranty: all products carry a two-year parts and labour warranty.",
        ]
    )
    files = [
        ("files", ("returns.pdf", pdf, "application/pdf")),
        ("files", ("leave.docx", _docx(), "application/octet-stream")),
        ("files", ("catalogue.xlsx", _xlsx(), "application/octet-stream")),
        ("files", ("song.mp3", b"x", "audio/mpeg")),
    ]
    paths = ["Quality/returns.pdf", "HR/leave.docx", "catalogue.xlsx", "song.mp3"]
    r = c.post("/api/documents/upload", files=files, data={"paths": paths}, headers=H)
    assert r.status_code == 200, r.text
    assert len(r.json()["created"]) == 3 and r.json()["skipped"] == ["song.mp3"]
    docs = _wait_ready(c, 3)
    assert all(d["status"] == "ready" for d in docs), docs
    assert {d["path"] for d in docs} == {"Quality/returns.pdf", "HR/leave.docx", "catalogue.xlsx"}

    # Cited answer (search mode, no LLM)
    res = _ask(c, "What is the return procedure for a defective product?")
    assert res["done"]["answered"] is True
    assert res["done"]["citations"][0]["document"] == "returns.pdf"
    assert res["done"]["citations"][0]["page"] == 1

    # Exact reference in a spreadsheet
    res = _ask(c, "Delivery time GX-4410")
    assert any(ci["document"] == "catalogue.xlsx" for ci in res["done"]["citations"])
    assert "10 working days" in res["text"]

    # Refusal when nothing is relevant
    res = _ask(c, "What is the revenue of the Japanese subsidiary?")
    assert res["done"]["answered"] is False
    assert "I couldn't find this information" in res["text"]
    assert res["done"]["citations"] == []

    # History and rating
    convs = c.get("/api/conversations").json()
    assert len(convs) == 3
    conv = c.get(f"/api/conversations/{convs[0]['id']}").json()
    msg_id = conv["messages"][-1]["id"]
    feedback = {"useful": False, "comment": "needs more detail"}
    assert c.post(f"/api/messages/{msg_id}/feedback", json=feedback, headers=H).status_code == 200

    stats = c.get("/api/stats").json()
    assert stats["questions"] == 3 and len(stats["unanswered"]) >= 1
    assert stats["unanswered"][0]["reason"] in ("no_answer", "not_useful")
    assert "Japanese subsidiary" in c.get("/api/stats/export/unanswered.csv").text

    # Deletion: no more results
    pdf_id = next(d["id"] for d in docs if d["name"] == "returns.pdf")
    assert c.delete(f"/api/documents/{pdf_id}", headers=H).status_code == 200
    res = _ask(c, "What is the return procedure for a defective product?")
    assert all(ci["document"] != "returns.pdf" for ci in res["done"]["citations"])


def test_llm_answer_with_citations(admin, monkeypatch):
    """With an LLM: the answer is streamed and only the cited sources are kept."""
    from app import llm
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_base_url", "http://llm.test/v1")

    async def fake_stream(messages, usage):
        assert "Document excerpts" in messages[-1]["content"]
        assert "in English" in messages[0]["content"]
        usage.update(prompt=120, completion=20)
        for part in ["Fill in the form ", "**15 days** in advance [1]."]:
            yield part

    async def fake_complete(messages, max_tokens=200):
        return "How do I request leave?"

    monkeypatch.setattr(llm, "stream", fake_stream)
    monkeypatch.setattr(llm, "complete", fake_complete)
    res = _ask(admin, "How do I request leave?")
    assert res["text"].endswith("[1].")
    assert [ci["n"] for ci in res["done"]["citations"]] == [1]
    assert res["done"]["citations"][0]["document"] == "leave.docx"
    # Follow-up question in the same thread
    res2 = _ask(admin, "And how many days before?", res["meta"]["conversation_id"])
    assert res2["meta"]["conversation_id"] == res["meta"]["conversation_id"]


def test_preview_and_export(admin):
    """PDF preview with the passage highlighted, text preview, Markdown and PDF export."""
    pdf = _pdf(["Evacuation instructions: go to the assembly point in the north car park."])
    admin.post("/api/documents/upload", files=[("files", ("evacuation.pdf", pdf, "application/pdf"))], headers=H)
    for _ in range(50):
        doc = next((d for d in admin.get("/api/documents").json()["documents"] if d["name"] == "evacuation.pdf"), None)
        if doc and doc["status"] == "ready":
            break
        time.sleep(0.1)
    p = admin.get(f"/api/documents/{doc['id']}/preview").json()
    assert p["kind"] == "pdf" and p["pages"] == 1
    chunk_id = int(next(iter(p["chunk_pages"])))
    img = admin.get(f"/api/documents/{doc['id']}/page/1.png", params={"chunk_id": chunk_id, "q": "car park"})
    assert img.status_code == 200 and img.content[:4] == b"\x89PNG"
    assert admin.get(f"/api/documents/{doc['id']}/page/9.png").status_code == 404

    xlsx = next(d for d in admin.get("/api/documents").json()["documents"] if d["extension"] == "xlsx")
    tp = admin.get(f"/api/documents/{xlsx['id']}/preview").json()
    assert tp["kind"] == "text" and "GX-4410" in tp["passages"][0]["text"]

    res = _ask(admin, "Where is the assembly point?")
    conv_id = res["meta"]["conversation_id"]
    md = admin.get(f"/api/conversations/{conv_id}/export.md").text
    assert md.startswith("# Where is the assembly point") and "evacuation.pdf" in md
    pdf_out = admin.get(f"/api/conversations/{conv_id}/export.pdf")
    assert pdf_out.content.startswith(b"%PDF")
    assert "assembly point" in pymupdf.open(stream=pdf_out.content, filetype="pdf")[0].get_text()

    r = admin.patch(f"/api/conversations/{conv_id}", json={"title": "Evacuation", "pinned": True}, headers=H).json()
    assert r["title"] == "Evacuation" and r["pinned"]
    assert admin.get("/api/conversations").json()[0]["id"] == conv_id


def test_french_language(admin, monkeypatch):
    """Language set to French: accents and French stop words are handled, answers come in French."""
    from app.config import get_settings
    from app.i18n import MESSAGES

    monkeypatch.setattr(get_settings(), "language", "fr")
    toks = tokenize("Quel est le d\u00e9lai de livraison pour la r\u00e9f\u00e9rence GX-4410 ?")
    assert "gx-4410" in toks and "delai" in toks and "le" not in toks

    res = _ask(admin, "xylophone quantique")
    assert res["done"]["answered"] is False and res["text"].startswith(MESSAGES["fr"]["not_found"])
    assert MESSAGES["fr"]["not_found_rephrase"] in res["text"]  # and what to try instead
    refused = admin.post("/api/documents/import", json={"paths": []})
    assert refused.json()["detail"] == MESSAGES["fr"]["request_refused"]


def test_document_list_is_paged(admin):
    everything = admin.get("/api/documents").json()
    assert everything["counts"]["all"] == len(everything["documents"]) == everything["total"]
    page = admin.get("/api/documents", params={"limit": 2, "offset": 1}).json()
    assert [d["id"] for d in page["documents"]] == [d["id"] for d in everything["documents"][1:3]]
    assert page["total"] == everything["total"]
    name = everything["documents"][0]["name"]
    found = admin.get("/api/documents", params={"q": name.upper()[:6]}).json()
    assert name in [d["name"] for d in found["documents"]] and found["total"] <= everything["total"]
    errors = admin.get("/api/documents", params={"status": "error"}).json()
    assert errors["total"] == everything["counts"]["error"]


def test_document_filter_is_literal(admin):
    files = [
        ("files", ("plan_a.txt", b"Plan A: first floor.", "text/plain")),
        ("files", ("planxa.txt", b"Plan X.", "text/plain")),
    ]
    admin.post("/api/documents/upload", files=files, data={"paths": ["plan_a.txt", "planxa.txt"]}, headers=H)
    names = [d["name"] for d in admin.get("/api/documents", params={"q": "plan_a"}).json()["documents"]]
    assert names == ["plan_a.txt"]


def test_focus_keeps_only_what_the_answer_uses():
    from app.rag import focus

    passage = (
        "1. The customer reports the defect within 30 days of delivery, with the order number.\n"
        "2. The technician opens a return ticket and sends a prepaid label within 48 hours.\n"
        "3. On receipt, the workshop checks the product within 5 working days."
    )
    assert focus(passage, "The workshop checks a returned product within 5 working days [1].") == [
        "3. On receipt, the workshop checks the product within 5 working days."
    ]
    assert len(focus(passage, "Report it within 30 days; a label comes within 48 hours [1].")) == 2
    assert focus(passage, "I couldn't find this information in your documents.") == []


def test_answer_continues_when_the_page_leaves(admin):
    """Leaving the conversation (the stream closed after its first event) does not stop the answer."""
    import time

    with admin.stream("POST", "/api/chat", json={"question": "What is the return procedure?"}, headers=H) as r:
        lines = r.iter_lines()
        assert next(lines).startswith("event: meta")
        conv_id = None
        for line in lines:
            if line.startswith("data:"):
                conv_id = json.loads(line[5:])["conversation_id"]
                break
    for _ in range(100):
        conv = admin.get(f"/api/conversations/{conv_id}").json()
        if not conv["generating"]:
            break
        time.sleep(0.05)
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["content"] and conv["messages"][1]["answered"] is not None
    assert admin.get(f"/api/conversations/{conv_id}/stream").status_code == 404  # nothing left to follow
    assert admin.post(f"/api/conversations/{conv_id}/stop", headers=H).json() == {"ok": True}


def test_a_partial_answer_is_not_a_refusal():
    """Only an answer that opens with the "not found" sentence is one: a partial answer saying what is missing
    keeps its sources and counts as answered."""
    from app import rag
    from app.i18n import t

    assert rag.is_refusal(t("not_found")) and rag.is_refusal(f"« {t('not_found')} »")
    assert not rag.is_refusal(f"Leave requests are made 15 days ahead [1]. {t('not_found')}")
    # Said in other words by a small model: still "not found" (no sources, the help, counted unanswered).
    assert rag.is_refusal("Les horaires de l'accueil en semaine ne sont pas mentionnés dans les documents fournis [1].")
    assert rag.is_refusal("Il n'y a aucune information sur ce sujet dans les extraits.")
    assert rag.is_refusal("The excerpts do not mention the opening hours.")
    # A short answer that is a "no", or a partial answer: not a refusal.
    assert not rag.is_refusal("Le produit n'est pas garanti au-delà de 2 ans [1].")
    assert not rag.is_refusal("Non, le parking n'est pas payant [1].")
    assert not rag.is_refusal("Les congés se posent 15 jours avant [1]. Je n'ai pas trouvé le nombre de jours.")


def test_a_question_answered_afterwards_is_not_a_gap():
    """Not found in the chosen folder, then found in all the documents: the documentation lacks nothing."""
    from types import SimpleNamespace as N

    from app.routers.stats import _gaps

    q = lambda text: N(content=text)  # noqa: E731
    a = lambda answered, rating=None: N(answered=answered, rating=rating)  # noqa: E731
    pairs = [
        (q("When does reception close on Friday?"), a(False)),
        (q("when does reception  close on friday"), a(True)),
        (q("What is the revenue in Japan?"), a(False)),
        (q("Who signs the orders?"), a(True, -1)),
    ]
    assert [x.content for x, _ in _gaps(pairs)] == ["What is the revenue in Japan?", "Who signs the orders?"]
