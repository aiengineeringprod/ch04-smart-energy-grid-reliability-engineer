"""Deterministic feature-hashing embedder. No network, no API key, identical output on every run."""

from __future__ import annotations

import hashlib
import itertools
import math
import re

_TOKEN = re.compile(r"[a-z0-9]+")


class HashingEmbedder:
    name = "hashing-deterministic-v1"

    def __init__(self, dim: int = 256) -> None:
        if dim < 16:
            raise ValueError("dim must be >= 16")
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _TOKEN.findall(text.lower())
        grams = tokens + [a + "_" + b for a, b in itertools.pairwise(tokens)]
        for gram in grams:
            digest = hashlib.blake2b(gram.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[index] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [round(v / norm, 6) for v in vec]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
