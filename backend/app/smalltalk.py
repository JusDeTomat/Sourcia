"""Conversation outside the documents: greetings, thanks, "what can you do?", "what do you know?".

These messages are not questions about the documents: answering "I couldn't find this information" to "hello"
is cold and useless. They are recognised (short messages, French and English, typos included) and answered
from what Sourcia holds: number of documents, folders, and example questions taken from the documents.

Lines starting with "→ " in an answer are suggestions: the interface shows them as questions to click.
"""

import random
import re
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import get_settings
from .i18n import t
from .models import Document, Folder
from .search import normalize

# Politeness and fillers removed before recognising the intent.
_FILLERS = re.compile(
    r"\b(s ?il (te|vous) pla[iî]t|stp|svp|please|pls|alors|donc|du coup|dis[- ]moi|hey|eh|bon|ok(ay)?|"
    r"sourcia|assistant|bot|toi|vous|exactement|concretement|en fait)\b"
)
_PATTERNS = {
    "greeting": r"(bonjour|bonsoir|salut|coucou|hello|hi|hey|yo|good (morning|afternoon|evening)|re)( a toi| tout le monde)?",
    "thanks": r"(merci|thanks?( you)?|thx|super|parfait|genial|top|cool|great|perfect|nickel|ca marche|c est bon)"
    r"( beaucoup| bien| merci| a toi| pour (ton|ta|votre) aide| for (the|your) help)*",
    "bye": r"(au revoir|bye|a plus|a bientot|bonne (journee|soiree)|see you|ciao)",
    "capabilities": r"(que|qu est[- ]ce que|quoi|what)? ?(peu[xt]|pouvez|sais|savez|can|could) ?(tu|vous|you)? ?"
    r"(faire|m aider|aider|do|help( me)?)( pour moi| for me)?( quoi)?|"
    r"(tu|vous) (peu[xt]|pouvez|sais|savez) faire quoi|"
    r"(a quoi|comment) (tu sers|sers tu|ca (marche|fonctionne)|tu (marches|fonctionnes))|"
    r"(qui|t) ?(es|etes)[- ]?(tu|vous)|(c est )?(qui|quoi) (es[- ]tu|tu es)|who are you|what are you|"
    r"(aide|help|comment (ca|tu) marche|how (does (it|this) work|do you work)|mode d emploi)|"
    r"(tu|vous) (sers|servez) a quoi|(c est )?quoi (ton|votre) (role|but)|what (is|s) (your (purpose|role)|this)",
    "overview": r"(que|qu est[- ]ce que|what)? ?(peu[xt]|pouvez|can) ?(tu|vous|you)? ?(me )?(dire|raconter|tell( me)?)|"
    r"(que|quoi|what) (sais|savez|know)[- ]?(tu|vous|you)?|(tu|vous) (sais|savez|connais|connaissez) quoi|"
    r"(quels?|quelles?|what|which) (documents?|fichiers?|files?|sujets?|topics?)( (as|avez)[- ]?(tu|vous)| do you have)?|"
    r"(de quoi|about what) (parlent|traitent) (mes|nos|les) (documents?|fichiers?)|"
    r"(qu|que) (y a|as)[- ]t?[- ]?(il|tu)( dans (mes|nos|les) (documents?|fichiers?))?|"
    r"what do (you|my documents) (contain|cover|know)|"
    r"(c est )?quoi (tes|vos|mes|nos|les) (documents?|fichiers?)|what (documents?|files?) do you (have|know)",
}
_COMPILED = {kind: re.compile(rf"^(?:{p})$") for kind, p in _PATTERNS.items()}


def intent(question: str) -> str | None:
    """ "greeting", "thanks", "bye", "capabilities", "overview", or None for a question about the documents."""
    text = normalize(question)
    text = re.sub(r"[^a-z0-9 ]+", " ", text.replace("'", " "))
    text = _FILLERS.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "greeting" if question.strip() else None
    if len(text.split()) > 9:  # a real question, even if it starts with "can you tell me"
        return None
    for kind in ("overview", "capabilities", "thanks", "bye", "greeting"):
        if _COMPILED[kind].match(text):
            return kind
    # "Bonjour, que peux-tu faire ?": a greeting followed by another intent.
    first, _, rest = text.partition(" ")
    if rest and _COMPILED["greeting"].match(first):
        return intent(rest) or None
    return None


def _library(db: Session) -> dict:
    counts = dict(db.query(Document.status, func.count()).group_by(Document.status).all())
    folders = [Path(f.path) for f in db.query(Folder).order_by(Folder.path)]
    from .sync import display_name

    ready = (
        db.query(Document.name, Document.folder)
        .filter(Document.status == "ready", Document.extension.notin_(["json", "yaml", "yml", "toml", "xml", "ini"]))
        .order_by(Document.updated_at.desc())
        .limit(200)
        .all()
    )
    return {
        "ready": counts.get("ready", 0),
        "pending": counts.get("pending", 0) + counts.get("processing", 0),
        "folders": [display_name(p) for p in folders][:6],
        "documents": ready,
    }


def _examples(lib: dict, n: int = 3) -> list[str]:
    """Example questions about real documents: "What does “Returns procedure” say?"."""
    names = []
    for name, _folder in lib["documents"]:
        title = name.rsplit(".", 1)[0].replace("_", " ").strip()
        if 3 <= len(title) <= 60 and not re.fullmatch(r"[\d\W_]+", title) and title not in names:
            names.append(title)
    random.Random(len(names)).shuffle(names)
    return [t("smalltalk_example", title=title) for title in names[:n]]


def _suggestions(items: list[str]) -> str:
    return "\n".join(f"→ {q}" for q in items)


def answer(kind: str, db: Session) -> str:
    s = get_settings()
    company = s.company_name or t("default_company")
    lib = _library(db)
    if kind == "thanks":
        return t("smalltalk_thanks")
    if kind == "bye":
        return t("smalltalk_bye")

    if not lib["ready"]:
        state = t("smalltalk_indexing", count=lib["pending"]) if lib["pending"] else t("smalltalk_empty")
        return f"{t('smalltalk_hello', company=company)}\n\n{state}"

    library = t("smalltalk_library", count=lib["ready"])
    if lib["folders"]:
        names = [f"**{f}**" for f in lib["folders"]]
        joined = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {t('and')} {names[-1]}"
        library += " " + t("smalltalk_folders", count=len(names), folders=joined)
    if lib["pending"]:
        library += " " + t("smalltalk_more_coming", count=lib["pending"])
    examples = _examples(lib) or [t("smalltalk_default_example")]
    mode = t("smalltalk_mode_ai") if s.llm_enabled else t("smalltalk_mode_search")

    if kind == "greeting":
        return f"{t('smalltalk_hello', company=company)} {library}\n\n{t('smalltalk_try')}\n{_suggestions(examples)}"
    if kind == "overview":
        return f"{library}\n\n{t('smalltalk_overview_try')}\n{_suggestions(examples)}"
    # capabilities
    return "\n".join(
        [
            t("smalltalk_capabilities", company=company),
            "",
            f"- {t('smalltalk_can_answer')}",
            f"- {t('smalltalk_can_cite')}",
            f"- {t('smalltalk_can_follow_up')}",
            f"- {t('smalltalk_can_scope')}",
            "",
            f"{library} {mode}",
            "",
            t("smalltalk_try"),
            _suggestions(examples),
        ]
    )


def not_found_help(db: Session, near: list[str]) -> str:
    """Added after "I couldn't find this information": what to try instead."""
    lines = [t("not_found_rephrase")]
    if near:
        lines.append(
            t("not_found_near", documents=", ".join(t("quote", text=n) for n in list(dict.fromkeys(near))[:3] if n))
        )
    lines.append(_suggestions([t("smalltalk_what_can_you_do")]))
    return "\n\n".join(lines[:-1]) + "\n" + lines[-1]
