"""Features 2, 13, 19: knowledge core with BM25 retrieval.

The local language model is allowed ONLY to (a) translate and (b) search in
the knowledge base / stored database. Answers are always built from retrieved
chunks with citations; when no chunk passes the score threshold the system
explicitly refuses instead of fabricating (no hallucination).
"""
from __future__ import annotations

import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(str(text))]


class BM25:
    """Standard Okapi BM25 — no external dependency."""

    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = corpus
        self.doc_len = [len(d) for d in corpus]
        self.avgdl = (sum(self.doc_len) / len(corpus)) if corpus else 0.0
        self.tfs = [Counter(d) for d in corpus]
        df = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(corpus)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(self, query: str, top_k: int = 5) -> list[tuple[int, float]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self.tfs):
            s = 0.0
            dl = self.doc_len[i] or 1
            for t in q:
                f = tf.get(t, 0)
                if not f or t not in self.idf:
                    continue
                s += self.idf[t] * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            scores.append((i, s))
        scores.sort(key=lambda x: -x[1])
        return scores[:top_k]


class KnowledgeCore:
    """Knowledge core over stored chunks (knowledge table or in-memory)."""

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.index = BM25([tokenize(c.get("text", "")) for c in chunks])

    @classmethod
    def from_store(cls, store) -> "KnowledgeCore":
        df = store.query("SELECT chunk_id, source, title, text FROM knowledge")
        chunks = df.to_dict("records") if not df.empty else []
        return cls(chunks)

    def search(self, query: str, top_k: int = 5, min_score: float = 0.1) -> list[dict]:
        hits = []
        for i, score in self.index.search(query, top_k=top_k * 2):
            if score < min_score:
                break
            c = self.chunks[i]
            hits.append({"score": round(score, 3), "title": c.get("title", ""),
                         "source": c.get("source", ""),
                         "snippet": c.get("text", "")[:400]})
            if len(hits) >= top_k:
                break
        return hits

    def answer(self, query: str, top_k: int = 3, min_score: float = 0.1) -> dict:
        """Retrieval-only Q&A. Never fabricates: returns refusal when the
        knowledge core has nothing relevant."""
        hits = self.search(query, top_k=top_k, min_score=min_score)
        if not hits:
            return {
                "answer": "پاسخی در هسته دانش برای این سؤال یافت نشد. "
                          "برای جلوگیری از پاسخ ساختگی، فقط به محتوای مستند پاسخ داده می‌شود.\n"
                          "(No relevant content found in the knowledge core; "
                          "refusing to fabricate an answer.)",
                "citations": [], "found": False,
            }
        lines = []
        for h in hits:
            lines.append(f"بر اساس هسته دانش ({h['source']} — {h['title']}):")
            lines.append(h["snippet"])
        return {"answer": "\n\n".join(lines), "citations": hits, "found": True}

    def stats(self) -> dict:
        return {"chunks": len(self.chunks),
                "sources": sorted({c.get("source", "") for c in self.chunks})}
