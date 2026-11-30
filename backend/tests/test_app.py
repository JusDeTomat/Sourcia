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
    d.add_heading("Congés payés", level=1)
    d.add_paragraph("Pour poser un congé, remplissez le formulaire dans l'intranet au moins 15 jours avant.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Tarifs"
    ws.append(["Code", "Produit", "Prix HT", "Délai de livraison"])
    ws.append(["GX-4410", "Pompe gamme X", 1290, "10 jours ouvrés"])
    ws.append(["GY-2001", "Pompe gamme Y", 990, "3 semaines"])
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


def _ask(client, question: str, conversation_id=None) -> dict:
    events = {}
    tokens = ""
    with client.stream("POST", "/api/chat", json={"question": question, "conversation_id": conversation_id}, headers=H) as r:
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


# --- Unitaires ---------------------------------------------------------------------

def test_tokenize_keeps_product_codes():
    toks = tokenize("Quel est le délai pour la référence GX-4410 ?")
    assert "gx-4410" in toks and "4410" in toks and "delai" in toks and "le" not in toks


def test_chunk_sizes():
    blocks = [Block(("Phrase de test numéro %d. " % i) * 20, page=i // 3 + 1) for i in range(40)]
    passages = chunk(blocks)
    assert len(passages) > 3
    assert all(count_tokens(p.text) <= 900 for p in passages)
    assert passages[0].page == 1


def test_extract_formats():
    blocks, pages = extract(_pdf(["Page un : retours", "Page deux : garantie"]), "pdf")
    assert pages == 2 and {b.page for b in blocks} == {1, 2}
    assert any("Congés" in (b.section or "") for b in extract(_docx(), "docx")[0])
    rows = extract(_xlsx(), "xlsx")[0]
    assert any("Code : GX-4410" in b.text and "10 jours" in b.text for b in rows)


# --- Parcours complet --------------------------------------------------------------

def test_csrf_header_required(client):
    assert client.post("/api/auth/login", json={"email": "a@b.fr", "password": "x"}).status_code == 403


def test_full_flow(admin):
    c = admin
    pdf = _pdf([
        "Procédure de retour d'un produit défectueux.\n\nLe client contacte le service après-vente sous 30 jours. "
        "Le technicien ouvre un ticket de retour et envoie une étiquette prépayée.",
        "Garantie : tous les produits sont garantis deux ans pièces et main d'œuvre.",
    ])
    files = [
        ("files", ("retours.pdf", pdf, "application/pdf")),
        ("files", ("conges.docx", _docx(), "application/octet-stream")),
        ("files", ("catalogue.xlsx", _xlsx(), "application/octet-stream")),
        ("files", ("photo.png", b"x", "image/png")),
    ]
    r = c.post("/api/documents", files=files, data={"paths": ["Qualité/retours.pdf", "RH/conges.docx", "catalogue.xlsx", "photo.png"]}, headers=H)
    assert r.status_code == 200, r.text
    assert len(r.json()["created"]) == 3 and r.json()["skipped"] == ["photo.png"]
    docs = _wait_ready(c, 3)
    assert all(d["status"] == "ready" for d in docs), docs
    assert {d["path"] for d in docs} == {"Qualité/retours.pdf", "RH/conges.docx", "catalogue.xlsx"}

    # Réponse sourcée (mode recherche, sans LLM)
    res = _ask(c, "Quelle est la procédure de retour d'un produit défectueux ?")
    assert res["done"]["answered"] is True
    assert res["done"]["citations"][0]["document"] == "retours.pdf"
    assert res["done"]["citations"][0]["page"] == 1

    # Référence exacte dans un tableau Excel
    res = _ask(c, "Délai de livraison GX-4410")
    assert any(ci["document"] == "catalogue.xlsx" for ci in res["done"]["citations"])
    assert "10 jours" in res["text"]

    # Refus si rien de pertinent
    res = _ask(c, "Quel est le chiffre d'affaires de la filiale japonaise ?")
    assert res["done"]["answered"] is False
    assert "Je n'ai pas trouvé cette information" in res["text"]
    assert res["done"]["citations"] == []

    # Historique et notation
    convs = c.get("/api/conversations").json()
    assert len(convs) == 3
    conv = c.get(f"/api/conversations/{convs[0]['id']}").json()
    msg_id = conv["messages"][-1]["id"]
    assert c.post(f"/api/messages/{msg_id}/feedback", json={"useful": False, "comment": "à compléter"}, headers=H).status_code == 200

    stats = c.get("/api/stats").json()
    assert stats["questions"] == 3 and len(stats["unanswered"]) >= 1
    csv = c.get("/api/stats/export/unanswered.csv")
    assert "chiffre d'affaires" in csv.text

    # Ouverture d'une source
    pdf_id = next(d["id"] for d in docs if d["name"] == "retours.pdf")
    f = c.get(f"/api/documents/{pdf_id}/file")
    assert f.status_code == 200 and f.content.startswith(b"%PDF")

    # Suppression : plus de résultat
    assert c.delete(f"/api/documents/{pdf_id}", headers=H).status_code == 200
    res = _ask(c, "Quelle est la procédure de retour d'un produit défectueux ?")
    assert all(ci["document"] != "retours.pdf" for ci in res["done"]["citations"])


def test_users_and_roles(admin):
    c = admin
    r = c.post("/api/users", json={"email": "paul@pme.fr", "name": "Paul"}, headers=H)
    assert r.status_code == 200
    token = r.json()["link"].rsplit("/", 1)[-1]

    from fastapi.testclient import TestClient

    from app.main import app

    u = TestClient(app)  # sans `with` : ne relance pas le cycle de vie de l'application
    r = u.post("/api/auth/reset", json={"token": token, "password": "nouveau-mot-de-passe"}, headers=H)
    assert r.status_code == 200, r.text
    assert u.get("/api/auth/me").json()["role"] == "user"
    assert u.get("/api/documents").status_code == 403
    assert u.get("/api/stats").status_code == 403
    # Lien à usage unique
    assert u.post("/api/auth/reset", json={"token": token, "password": "encore-un-autre"}, headers=H).status_code == 400
    # Conversations d'autrui inaccessibles
    other = c.get("/api/conversations").json()[0]["id"]
    assert u.get(f"/api/conversations/{other}").status_code == 404

    assert c.post("/api/auth/login", json={"email": "paul@pme.fr", "password": "faux-mot-de-passe"}, headers=H).status_code == 401


def test_mfa(admin):
    import pyotp

    c = admin
    secret = c.post("/api/auth/mfa/setup", headers=H).json()["secret"]
    assert c.post("/api/auth/mfa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=H).status_code == 200
    c.post("/api/auth/logout", headers=H)
    r = c.post("/api/auth/login", json={"email": "admin@pme.fr", "password": "motdepasse-solide"}, headers=H)
    assert r.json()["mfa_required"] is True
    assert c.post("/api/auth/mfa", json={"ticket": r.json()["ticket"], "code": "000000"}, headers=H).status_code == 401
    r = c.post("/api/auth/mfa", json={"ticket": r.json()["ticket"], "code": pyotp.TOTP(secret).now()}, headers=H)
    assert r.status_code == 200
    assert c.get("/api/auth/me").json()["mfa_enabled"] is True


def test_llm_answer_with_citations(admin, monkeypatch):
    """Chemin avec LLM : la réponse est diffusée en flux et seules les sources citées sont gardées."""
    from app import llm
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_base_url", "http://llm.test/v1")

    async def fake_stream(messages, usage):
        assert "Extraits des documents" in messages[-1]["content"]
        usage.update(prompt=120, completion=20)
        for part in ["Remplissez le formulaire ", "**15 jours** avant [1]."]:
            yield part

    async def fake_complete(messages, max_tokens=200):
        return "Comment poser un congé ?"

    monkeypatch.setattr(llm, "stream", fake_stream)
    monkeypatch.setattr(llm, "complete", fake_complete)
    res = _ask(admin, "Comment je pose un congé ?")
    assert res["text"].endswith("[1].")
    assert [ci["n"] for ci in res["done"]["citations"]] == [1]
    assert res["done"]["citations"][0]["document"] == "conges.docx"
    # Question de suivi dans le même fil
    res2 = _ask(admin, "Et combien de jours avant ?", res["meta"]["conversation_id"])
    assert res2["meta"]["conversation_id"] == res["meta"]["conversation_id"]
