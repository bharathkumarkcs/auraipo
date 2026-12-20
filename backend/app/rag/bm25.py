"""Okapi BM25 over in-memory documents (own implementation; no library, no licence question)."""

from __future__ import annotations

import math
from collections import Counter

from app.rag.tokens import query_terms, search_terms

K1 = 1.5
B = 0.75


class BM25:
    def __init__(self, k1: float = K1, b: float = B) -> None:
        self.k1, self.b = k1, b
        self._tf: list[Counter[str]] = []
        self._len: list[int] = []
        self._df: Counter[str] = Counter()
        self._avg = 0.0

    def fit(self, texts: list[str]) -> None:
        self._tf = [Counter(search_terms(t)) for t in texts]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._df = Counter(term for tf in self._tf for term in tf)
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0

    def score(self, query: str, index: int) -> float:
        n = len(self._tf)
        tf, length = self._tf[index], self._len[index]
        total = 0.0
        for term in set(query_terms(query)):
            freq = tf.get(term, 0)
            if not freq:
                continue
            idf = math.log(1.0 + (n - self._df[term] + 0.5) / (self._df[term] + 0.5))
            norm = freq * (self.k1 + 1.0)
            denom = freq + self.k1 * (1.0 - self.b + self.b * length / (self._avg or 1.0))
            total += idf * norm / denom
        return total
