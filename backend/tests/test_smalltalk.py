"""Greetings and questions about Sourcia itself get a real answer, not "I couldn't find this information"."""

import json

import pytest

from app.smalltalk import intent

from .conftest import H


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ("Bonjour", "greeting"),
        ("salut !", "greeting"),
        ("Hello", "greeting"),
        ("que peux tu me dire", "overview"),
        ("quels documents as-tu ?", "overview"),
        ("what do you know?", "overview"),
        ("Que peux-tu faire ?", "capabilities"),
        ("que peut tu faire", "capabilities"),
        ("bonjour, que peux-tu faire ?", "capabilities"),
        ("tu sers à quoi ?", "capabilities"),
        ("Hello, what can you do?", "capabilities"),
        ("aide", "capabilities"),
        ("merci beaucoup", "thanks"),
        ("ok merci", "thanks"),
        ("au revoir", "bye"),
    ],
)
def test_conversational_messages(message, kind):
    assert intent(message) == kind


@pytest.mark.parametrize(
    "question",
    [
        "Que peux-tu me dire sur la garantie ?",
        "Quel est le délai de livraison ?",
        "Peux-tu me donner le tarif de la pompe GX-4410 ?",
        "merci de me donner le prix",
        "what can you tell me about returns?",
        "Comment ça marche la procédure de retour ?",
        "C'est quoi le délai ?",
        "Que faire en cas d'accident ?",
    ],
)
def test_questions_about_the_documents_are_not_small_talk(question):
    assert intent(question) is None


def _ask(client, question):
    body = client.post("/api/chat", json={"question": question}, headers=H).text
    return json.loads(body.split("event: done\ndata: ")[1].split("\n")[0])


def test_what_can_you_do(admin):
    msg = _ask(admin, "What can you do?")
    assert msg["answered"] is True and msg["citations"] == []
    assert "documents" in msg["content"] and "\n→ " in msg["content"]  # clickable example questions


def test_not_found_suggests_what_to_do(admin):
    msg = _ask(admin, "What is the share price of Zorglub Holdings on the Nasdaq?")
    assert msg["answered"] is False
    assert msg["content"].startswith("I couldn't find this information") and "→ What can you do?" in msg["content"]
