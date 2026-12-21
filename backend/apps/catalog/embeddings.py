"""Embedders sit behind a Protocol. The default HASH embedder is deterministic and offline (tests,
CI, demos); FASTEMBED loads a local open model (bge-small, 384-d) when installed."""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

from django.conf import settings

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "at",
        "for",
        "is",
        "are",
        "with",
        "this",
        "that",
        "it",
        "its",
        "be",
    ]
)


class Embedder(Protocol):
    model_name: str
    dimensions: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Bag-of-words hashing into a fixed-size unit vector. Crude but deterministic and free."""

    def __init__(self, dimensions: int = 384, model_name: str = "hash-384") -> None:
        self.dimensions = dimensions
        self.model_name = model_name

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def _one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]
        for token in tokens:
            digest = hashlib.md5(token.encode(), usedforsecurity=False).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
            vector[(index * 7 + 3) % self.dimensions] += 0.5
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


class FastEmbedEmbedder:
    def __init__(self, model_name: str, dimensions: int = 384) -> None:
        from fastembed import TextEmbedding  # optional dependency

        self.model_name = model_name
        self.dimensions = dimensions
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self._model.embed(texts)]


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    if settings.EMBEDDER == "FASTEMBED":
        return FastEmbedEmbedder(settings.EMBEDDING_MODEL, settings.EMBEDDING_DIMENSIONS)
    return HashEmbedder(settings.EMBEDDING_DIMENSIONS, settings.EMBEDDING_MODEL)
