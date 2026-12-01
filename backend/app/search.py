"""Hybrid search: BM25 (keywords, exact references) + vector similarity, merged with reciprocal rank fusion.

The index lives in memory and is rebuilt from the database at startup (15,000 documents, about 65,000 passages:
a few seconds and a few hundred MB).
"""

import math
import os
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sqlalchemy.orm import Session

from .i18n import GENERIC_WORDS, QUESTION_WORDS, STOPWORDS, SUFFIXES, SYNONYMS
from .models import Chunk, Document

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_./][a-z0-9]+)*")


# Combining marks left by NFKD decomposition (accents): "é" -> "e" + U+0301.
COMBINING_RE = re.compile("[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]")


def normalize(text: str) -> str:
    text = text.lower()
    if text.isascii():
        return text
    return COMBINING_RE.sub("", unicodedata.normalize("NFKD", text))


@lru_cache(maxsize=500_000)  # the vocabulary is small next to the number of words indexed
def _stem(word: str) -> str:
    if word.isdigit() or len(word) <= 3:
        return word
    if len(word) == 4:
        # Short plurals: cars -> car, days -> day (but not "plus", "this", "less").
        return word[:-1] if word.endswith("s") and not word.endswith(("ss", "us", "is")) else word
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


CAMEL_RE = re.compile(r"[A-Za-z][a-z0-9]*[A-Z][A-Za-z0-9]*")
CAMEL_HINT = re.compile(r"[a-z0-9][A-Z]")  # cheap test: most texts have no camelCase identifier
SEPARATORS_RE = re.compile(r"[-_./]")


@lru_cache(maxsize=500_000)
def _terms(tok: str) -> tuple[str, ...]:
    """Index terms of one normalised token (cached: the same words come back all the time)."""
    if tok in STOPWORDS:
        return ()
    if tok.isalnum():
        return (_stem(tok),)
    # Compound reference (AB-1234): keep the full form and its parts. Compounds made of words only
    # ("e-mail", "doit-il", "after-sales") are just their words.
    parts = tuple(_stem(p) for p in SEPARATORS_RE.split(tok) if p and p not in STOPWORDS)
    return (tok, *parts) if any(c.isdigit() for c in tok) else parts


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    # Code identifiers in camelCase (getUserName): their words are searchable too.
    if CAMEL_HINT.search(text):
        for ident in CAMEL_RE.findall(text):
            words = re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", ident)
            tokens.extend(_stem(normalize(w)) for w in words if len(w) > 1)
    for tok in TOKEN_RE.findall(normalize(text)):
        tokens.extend(_terms(tok))
    return tokens


def _build_thesaurus() -> dict[str, set[str]]:
    related: dict[str, set[str]] = {}
    for group in SYNONYMS:
        tokens = set(tokenize(group))
        for t in tokens:
            related.setdefault(t, set()).update(tokens - {t})
    return related


THESAURUS = _build_thesaurus()


def _is_reference(term: str) -> bool:
    """Product codes, order numbers...: letters and digits mixed, or a compound like GX-4410."""
    return any(c.isdigit() for c in term) and (any(c.isalpha() for c in term) or any(c in term for c in "-_./"))


SYNONYM_WEIGHT = 0.6  # a synonym match counts a bit less than the word itself
RELATED_WEIGHT = 0.45  # a word of the same family counts a bit less than a synonym
FAMILY_PREFIX = 5  # words sharing this many first letters (and most of the shorter one) are of the same family
TYPO_WEIGHT = 0.8  # a corrected misspelling counts almost like the word itself


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Optimal string alignment distance (a swap of two letters counts as one edit), stopping above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


GENERIC_TERMS = {t for w in GENERIC_WORDS for t in tokenize(w)}
# Compared after stemming, like every token ("temps" -> "temp").
QUESTION_STEMS = {t for w in QUESTION_WORDS for t in tokenize(w)} | {normalize(w) for w in QUESTION_WORDS}
GENERIC_FACTOR = 0.15  # generic words count little when judging coverage


@dataclass
class QueryTerm:
    term: str
    alternatives: frozenset[str]  # synonyms from the thesaurus
    related: frozenset[str] = frozenset()  # same word family in the indexed text (deliver-ed / deliver-y)
    typos: frozenset[str] = frozenset()  # indexed words this one is a misspelling of (warrenty -> warranty)


def query_terms(query: str) -> list[QueryTerm]:
    """Topic words of a question, each with its synonyms. Question words ("how long", "what") are dropped."""
    seen, out = set(), []
    for tok in tokenize(query):
        if tok in seen or tok in QUESTION_STEMS:
            continue
        seen.add(tok)
        out.append(QueryTerm(tok, frozenset(THESAURUS.get(tok, ()))))
    return out


@dataclass
class Hit:
    chunk_id: int
    document_id: int
    score: float
    keyword_coverage: float  # weighted share of the question's topic words found in the passage
    similarity: float | None


class SearchIndex:
    K1, B = 1.4, 0.75

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tf: dict[int, Counter] = {}
        self._len: dict[int, int] = {}
        self._doc: dict[int, int] = {}
        self._chunks_of: dict[int, list[int]] = {}  # document -> its passages
        self._postings: dict[str, set[int]] = {}
        self._families: dict[str, set[str]] = {}  # first letters -> indexed words
        self._by_initial: dict[str, set[str]] = {}  # first letter -> indexed words (spelling correction)
        self._vec: dict[int, np.ndarray] = {}
        self._matrix: np.ndarray | None = None
        self._matrix_ids: list[int] = []
        self._dirty = True

    # --- Updates --------------------------------------------------------------------

    ready = False  # False until the index has been loaded from the database at startup

    def load(self, db: Session) -> None:
        with self._lock:
            lock = self._lock
            self.__init__()
            self._lock = lock
            q = db.query(Chunk.id, Chunk.document_id, Chunk.text, Chunk.embedding, Chunk.section, Document.name).join(
                Document
            )
            for cid, did, text, emb, section, name in q.yield_per(2000):
                self._add(cid, did, text, emb, section, name)
            self.ready = True

    def add_document(self, chunks: list[Chunk], title: str = "") -> None:
        with self._lock:
            for c in chunks:
                self._add(c.id, c.document_id, c.text, c.embedding, c.section, title)

    def remove_document(self, document_id: int) -> None:
        with self._lock:
            for cid in self._chunks_of.pop(document_id, []):
                for term in self._tf[cid]:
                    s = self._postings.get(term)
                    if s:
                        s.discard(cid)
                        if not s:
                            del self._postings[term]
                            key = self._family_key(term)
                            if key and key in self._families:
                                self._families[key].discard(term)
                            self._by_initial.get(term[:1], set()).discard(term)
                del self._tf[cid], self._len[cid], self._doc[cid]
                self._vec.pop(cid, None)
            self._dirty = True

    def _family_key(self, term: str) -> str | None:
        return term[:FAMILY_PREFIX] if len(term) >= FAMILY_PREFIX and term.isalpha() else None

    def expand(self, qterms: list[QueryTerm]) -> list[QueryTerm]:
        """Adds to each topic word the indexed words of the same family."""
        out = []
        for qt in qterms:
            key = self._family_key(qt.term)
            family = set()
            if key:
                for other in self._families.get(key, ()):
                    shorter = min(len(other), len(qt.term))
                    common = len(os.path.commonprefix([other, qt.term]))  # noqa: RUF071 (letters, not paths)
                    if other != qt.term and other not in qt.alternatives and common >= 0.7 * shorter:
                        family.add(other)
            out.append(QueryTerm(qt.term, qt.alternatives, frozenset(family), self._corrections(qt)))
        return out

    def _corrections(self, qt: QueryTerm) -> frozenset[str]:
        """For a word found nowhere in the documents, the indexed words it is probably a misspelling of."""
        term = qt.term
        if len(term) < 5 or not term.isalpha() or term in self._postings or term in GENERIC_TERMS:
            return frozenset()
        if any(t in self._postings for t in qt.alternatives):
            return frozenset()
        limit = 1 if len(term) <= 6 else 2
        return frozenset(
            w
            for w in self._by_initial.get(term[0], ())
            if abs(len(w) - len(term)) <= limit and _edit_distance(term, w, limit) <= limit
        )

    def _add(self, cid: int, did: int, text: str, emb: bytes | None, section: str | None, title: str = "") -> None:
        # The document title and the section heading give context to every passage ("Expense policy").
        title = title.rsplit(".", 1)[0]
        tokens = tokenize(f"{title} {section or ''} {text}")
        tf = Counter(tokens)
        self._tf[cid] = tf
        self._len[cid] = len(tokens)
        self._doc[cid] = did
        self._chunks_of.setdefault(did, []).append(cid)
        for term in tf:
            if term not in self._postings:
                key = self._family_key(term)
                if key:
                    self._families.setdefault(key, set()).add(term)
                if term.isalpha() and len(term) >= 4:
                    self._by_initial.setdefault(term[0], set()).add(term)
            self._postings.setdefault(term, set()).add(cid)
        if emb:
            v = np.frombuffer(emb, dtype=np.float32)
            n = np.linalg.norm(v)
            if n > 0:
                self._vec[cid] = v / n
        self._dirty = True

    def set_vectors(self, vectors: dict[int, bytes]) -> None:
        """Adds or replaces the vectors of already indexed passages."""
        with self._lock:
            for cid, emb in vectors.items():
                if cid not in self._tf or not emb:
                    continue
                v = np.frombuffer(emb, dtype=np.float32)
                n = np.linalg.norm(v)
                if n > 0:
                    self._vec[cid] = v / n
            self._dirty = True

    @property
    def size(self) -> int:
        return len(self._tf)

    # --- Search ---------------------------------------------------------------------

    def _idf(self, term: str) -> float:
        n = len(self._tf)
        df = len(self._postings.get(term, ()))
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def _weight(self, qt: QueryTerm) -> float:
        """Importance of a topic word: its rarity. A word found nowhere (nor its synonyms) weighs the most:
        a question about something absent from the documents should not be answered."""
        if qt.term in self._postings:
            weight = self._idf(qt.term)
        else:
            known = [t for t in (*qt.alternatives, *qt.related, *qt.typos) if t in self._postings]
            weight = max(self._idf(t) for t in known) if known else self._idf("\0")  # \0: a word found nowhere
        return weight * (GENERIC_FACTOR if qt.term in GENERIC_TERMS else 1.0)

    def _bm25(self, qterms: list[QueryTerm], limit: int, allowed: set[int] | None = None) -> list[tuple[int, float]]:
        n = len(self._tf)
        if not n or not qterms:
            return []
        avg = sum(self._len.values()) / n
        scores: dict[int, float] = {}
        for qt in qterms:
            # Score of this topic word in each passage: the best of the word itself and its synonyms.
            best: dict[int, float] = {}
            candidates = [
                (qt.term, 1.0),
                *((t, TYPO_WEIGHT) for t in qt.typos),
                *((a, SYNONYM_WEIGHT) for a in qt.alternatives),
                *((r, RELATED_WEIGHT) for r in qt.related),
            ]
            for term, factor in candidates:
                post = self._postings.get(term)
                if not post:
                    continue
                idf = self._idf(term)
                # Compound references (product codes) weigh more.
                boost = 2.0 if any(c in term for c in "-_./") or any(ch.isdigit() for ch in term) else 1.0
                for cid in post:
                    if allowed is not None and self._doc[cid] not in allowed:
                        continue
                    f = self._tf[cid][term]
                    denom = f + self.K1 * (1 - self.B + self.B * self._len[cid] / avg)
                    value = factor * boost * idf * f * (self.K1 + 1) / denom
                    if value > best.get(cid, 0.0):
                        best[cid] = value
            for cid, value in best.items():
                scores[cid] = scores.get(cid, 0.0) + value
        return sorted(scores.items(), key=lambda x: -x[1])[:limit]

    def coverage(self, qterms: list[QueryTerm], tf: Counter) -> float:
        """Weighted share of the question's topic words present in a passage (synonyms count at a lower weight)."""
        total = covered = 0.0
        missing_reference = False
        for qt in qterms:
            w = self._weight(qt) or 1e-3  # a question made only of generic words still counts them
            total += w
            if qt.term in tf:
                covered += w
            elif any(t in tf for t in qt.typos):
                covered += w * TYPO_WEIGHT
            elif any(alt in tf for alt in qt.alternatives):
                covered += w * SYNONYM_WEIGHT
            elif any(rel in tf for rel in qt.related):
                covered += w * RELATED_WEIGHT
            elif _is_reference(qt.term):
                missing_reference = True
        score = covered / total if total else 0.0
        # Asking about a precise reference (GX-9999, invoice 2024-118) that the passage lacks: it does not answer.
        return score * 0.5 if missing_reference else score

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
            mask = np.fromiter(
                (self._doc[c] in allowed for c in self._matrix_ids), dtype=bool, count=len(self._matrix_ids)
            )
            sims = np.where(mask, sims, -np.inf)
        top = [i for i in np.argsort(-sims)[:limit] if np.isfinite(sims[i])]
        return [(self._matrix_ids[i], float(sims[i])) for i in top]

    def search(
        self, query: str, qvec: np.ndarray | None = None, k: int = 6, allowed: set[int] | None = None
    ) -> list[Hit]:
        """`allowed` restricts the search to some documents (question scope)."""
        with self._lock:
            qterms = self.expand(query_terms(query))
            bm = self._bm25(qterms, 40, allowed)
            vec = self._vector(qvec, 40, allowed) if qvec is not None else []
            sims = dict(vec)

            # Reciprocal rank fusion (RRF).
            fused: dict[int, float] = {}
            for rank, (cid, _) in enumerate(bm):
                fused[cid] = fused.get(cid, 0.0) + 1 / (60 + rank)
            for rank, (cid, _) in enumerate(vec):
                fused[cid] = fused.get(cid, 0.0) + 1 / (60 + rank)

            hits = []
            for cid, score in sorted(fused.items(), key=lambda x: -x[1])[: k * 4]:
                tf = self._tf.get(cid)
                if tf is None:
                    continue
                hits.append(Hit(cid, self._doc[cid], score, self.coverage(qterms, tf), sims.get(cid)))

            # Rerank: passages covering the most (and the rarest) topic words of the question first,
            # then at most 3 passages per document to diversify the sources.
            hits.sort(key=lambda h: -(h.score * (0.5 + h.keyword_coverage) ** 2))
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

    def keyword_search(
        self, query: str, limit: int = 50, allowed: set[int] | None = None
    ) -> list[tuple[int, int, float]]:
        """Keyword-only search (Search page): (passage, document, score)."""
        with self._lock:
            return [
                (cid, self._doc[cid], score)
                for cid, score in self._bm25(self.expand(query_terms(query)), limit, allowed)
            ]


def highlight_spans(text: str, query: str) -> list[tuple[int, int]]:
    """Positions of the words matching the query (accents and plurals ignored)."""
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
