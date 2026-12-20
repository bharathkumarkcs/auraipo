"""Embedders (Playbook 5.3). The default for tests is a deterministic hashing embedder.

`E5Embedder` wraps multilingual-e5-small through sentence-transformers and imports it lazily; it
is optional and nothing in the default install needs torch. Vectors are unit length, so cosine
similarity is a dot product. Similarity scores are plain floats (they are not money).
"""

from __future__ import annotations

import hashlib
import importlib
import math
from collections.abc import Sequence
from typing import Protocol

from app.rag.tokens import search_terms

Vector = tuple[float, ...]
DEFAULT_DIM = 256


class EmbedderUnavailableError(RuntimeError):
    """The optional embedding model is not installed."""


class Embedder(Protocol):
    def embed_passages(self, texts: Sequence[str]) -> list[Vector]: ...
    def embed_query(self, text: str) -> Vector: ...


def _normalise(values: list[float]) -> Vector:
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return tuple(values)
    return tuple(v / norm for v in values)


def cosine(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


class HashingEmbedder:
    """Signed feature hashing of unigrams and bigrams. Deterministic across runs and machines."""

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        self.dim = dim

    def _embed(self, text: str) -> Vector:
        terms = search_terms(text)
        features = terms + [f"{a}_{b}" for a, b in zip(terms, terms[1:], strict=False)]
        values = [0.0] * self.dim
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            number = int.from_bytes(digest, "big")
            values[number % self.dim] += 1.0 if (number >> 63) & 1 else -1.0
        return _normalise(values)

    def embed_passages(self, texts: Sequence[str]) -> list[Vector]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> Vector:
        return self._embed(text)


class E5Embedder:
    """multilingual-e5-small, local. Needs `sentence-transformers` (not installed by default)."""

    MODEL = "intfloat/multilingual-e5-small"

    def __init__(self, model_name: str | None = None) -> None:
        try:
            st = importlib.import_module("sentence_transformers")
        except ImportError as exc:
            raise EmbedderUnavailableError(
                "sentence-transformers is not installed; use HashingEmbedder or install it"
            ) from exc
        self._model = st.SentenceTransformer(model_name or self.MODEL)

    def _encode(self, prefix: str, texts: Sequence[str]) -> list[Vector]:
        raw = self._model.encode([f"{prefix}: {t}" for t in texts], normalize_embeddings=True)
        return [tuple(float(v) for v in row) for row in raw]

    def embed_passages(self, texts: Sequence[str]) -> list[Vector]:
        return self._encode("passage", texts)

    def embed_query(self, text: str) -> Vector:
        return self._encode("query", [text])[0]
