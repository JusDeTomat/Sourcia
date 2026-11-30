"""Recherche hybride : BM25 (mots-clés, références exactes) + similarité vectorielle, fusionnées par RRF.

L'index est tenu en mémoire et reconstruit au démarrage depuis la base. Avec une instance par client
et jusqu'à 5 000 documents, cela reste léger (quelques dizaines de milliers de passages).
"""

import math
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session

from .models import Chunk

STOPWORDS = set(
    """a ai au aux avec c ce ces cet cette d dans de des du elle en est et etre il ils j je l la le les
    leur leurs lui m ma mais me mes moi mon n ne nos notre nous on ou par pas pour qu que quel quelle
    quelles quels qui s sa sans se ses son sont sur t ta te tes toi ton tu un une vos votre vous y
    comment combien quoi quand dois doit peut peux faut faire fait est-ce the of and to in is""".split()
)

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_./][a-z0-9]+)*")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _stem(word: str) -> str:
    if word.isdigit() or len(word) <= 4:
        return word
    for suffix in ("ements", "ement", "ations", "ation", "euses", "euse", "eurs", "eur", "ees", "es", "s", "x", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for tok in TOKEN_RE.findall(normalize(text)):
        if tok in STOPWORDS:
            continue
        if any(c in tok for c in "-_./"):
            # Référence composée (AB-1234) : on garde la forme complète et ses parties.
            tokens.append(tok)
            tokens.extend(_stem(p) for p in re.split(r"[-_./]", tok) if p and p not in STOPWORDS)
        else:
            tokens.append(_stem(tok))
    return tokens


@dataclass
class Hit:
    chunk_id: int
    document_id: int
    score: float
    keyword_coverage: float  # part des termes de la question présents dans le passage
    similarity: float | None


class SearchIndex:
    K1, B = 1.4, 0.75

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tf: dict[int, Counter] = {}
        self._len: dict[int, int] = {}
        self._doc: dict[int, int] = {}
        self._postings: dict[str, set[int]] = {}
        self._vec: dict[int, np.ndarray] = {}
        self._matrix: np.ndarray | None = None
        self._matrix_ids: list[int] = []
        self._dirty = True

    # --- Mise à jour ---------------------------------------------------------------

    def load(self, db: Session) -> None:
        with self._lock:
            self.__init__()
            q = db.query(Chunk.id, Chunk.document_id, Chunk.text, Chunk.embedding, Chunk.section)
            for cid, did, text, emb, section in q.yield_per(2000):
                self._add(cid, did, text, emb, section)

    def add_document(self, chunks: list[Chunk]) -> None:
        with self._lock:
            for c in chunks:
                self._add(c.id, c.document_id, c.text, c.embedding, c.section)

    def remove_document(self, document_id: int) -> None:
        with self._lock:
            for cid in [c for c, d in self._doc.items() if d == document_id]:
                for term in self._tf[cid]:
                    s = self._postings.get(term)
                    if s:
                        s.discard(cid)
                        if not s:
                            del self._postings[term]
                del self._tf[cid], self._len[cid], self._doc[cid]
                self._vec.pop(cid, None)
            self._dirty = True

    def _add(self, cid: int, did: int, text: str, emb: bytes | None, section: str | None) -> None:
        tokens = tokenize(f"{section or ''} {text}")
        tf = Counter(tokens)
        self._tf[cid] = tf
        self._len[cid] = len(tokens)
        self._doc[cid] = did
        for term in tf:
            self._postings.setdefault(term, set()).add(cid)
        if emb:
            v = np.frombuffer(emb, dtype=np.float32)
            n = np.linalg.norm(v)
            if n > 0:
                self._vec[cid] = v / n
        self._dirty = True

    @property
    def size(self) -> int:
        return len(self._tf)

    @property
    def has_vectors(self) -> bool:
        return bool(self._vec)

    # --- Recherche ----------------------------------------------------------------

    def _bm25(self, terms: list[str], limit: int, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        n = len(self._tf)
        if not n or not terms:
            return []
        avg = sum(self._len.values()) / n
        scores: dict[int, float] = {}
        for term in set(terms):
            post = self._postings.get(term)
            if not post:
                continue
            idf = math.log(1 + (n - len(post) + 0.5) / (len(post) + 0.5))
            # Les références composées (codes produit) pèsent davantage.
            boost = 2.0 if any(c in term for c in "-_./") or any(ch.isdigit() for ch in term) else 1.0
            for cid in post:
                if allowed is not None and self._doc[cid] not in allowed:
                    continue
                f = self._tf[cid][term]
                denom = f + self.K1 * (1 - self.B + self.B * self._len[cid] / avg)
                scores[cid] = scores.get(cid, 0.0) + boost * idf * f * (self.K1 + 1) / denom
        return sorted(scores.items(), key=lambda x: -x[1])[:limit]

    def _vector(self, qvec: np.ndarray, limit: int, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        if not self._vec:
            return []
        if self._dirty or self._matrix is None:
            self._matrix_ids = list(self._vec)
            self._matrix = np.stack([self._vec[i] for i in self._matrix_ids])
            self._dirty = False
        if self._matrix.shape[1] != qvec.shape[0]:
            return []
        q = qvec / (np.linalg.norm(qvec) or 1.0)
        sims = self._matrix @ q
        if allowed is not None:
            mask = np.fromiter((self._doc[c] in allowed for c in self._matrix_ids), dtype=bool, count=len(self._matrix_ids))
            sims = np.where(mask, sims, -np.inf)
        top = [i for i in np.argsort(-sims)[:limit] if np.isfinite(sims[i])]
        return [(self._matrix_ids[i], float(sims[i])) for i in top]

    def search(self, query: str, qvec: np.ndarray | None = None, k: int = 6, allowed: set[int] | None = None) -> list[Hit]:
        """`allowed` limite la recherche à certains documents (filtre de la question)."""
        with self._lock:
            terms = tokenize(query)
            unique_terms = set(terms)
            bm = self._bm25(terms, 40, allowed)
            vec = self._vector(qvec, 40, allowed) if qvec is not None else []
            sims = dict(vec)

            # Fusion par rang réciproque (RRF).
            fused: dict[int, float] = {}
            for rank, (cid, _) in enumerate(bm):
                fused[cid] = fused.get(cid, 0.0) + 1 / (60 + rank)
            for rank, (cid, _) in enumerate(vec):
                fused[cid] = fused.get(cid, 0.0) + 1 / (60 + rank)

            hits = []
            for cid, score in sorted(fused.items(), key=lambda x: -x[1])[: k * 3]:
                tf = self._tf.get(cid)
                if tf is None:
                    continue
                coverage = sum(1 for t in unique_terms if t in tf) / max(len(unique_terms), 1)
                hits.append(Hit(cid, self._doc[cid], score, coverage, sims.get(cid)))

            # Reclassement léger : on favorise les passages qui couvrent le plus de termes de la question,
            # puis on limite à 3 passages par document pour diversifier les sources.
            hits.sort(key=lambda h: -(h.score * (1 + h.keyword_coverage)))
            per_doc: Counter = Counter()
            out = []
            for h in hits:
                if per_doc[h.document_id] >= 3:
                    continue
                per_doc[h.document_id] += 1
                out.append(h)
                if len(out) >= k:
                    break
            return out

    def keyword_search(self, query: str, limit: int = 50, allowed: set[int] | None = None) -> list[tuple[int, int, float]]:
        """Recherche par mots-clés seule (page Recherche) : (passage, document, score)."""
        with self._lock:
            return [(cid, self._doc[cid], score) for cid, score in self._bm25(tokenize(query), limit, allowed)]


def highlight_spans(text: str, query: str) -> list[tuple[int, int]]:
    """Positions des mots du texte qui correspondent à la requête (accents et pluriels ignorés)."""
    terms = set(tokenize(query))
    spans = []
    for m in re.finditer(r"[\w][\w\-./]*", text):
        word = m.group(0).rstrip(".-/")
        if not word:
            continue
        toks = tokenize(word)
        if toks and (toks[0] in terms or any(t in terms for t in toks)):
            spans.append((m.start(), m.start() + len(word)))
    return spans


index = SearchIndex()
