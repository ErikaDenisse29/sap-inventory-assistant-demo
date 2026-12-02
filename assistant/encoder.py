"""Sentence encoders.

The thesis system used a multilingual Sentence-Transformer. This demo uses one when the
`sentence-transformers` package and model are available, and otherwise falls back to a
character n-gram TF-IDF encoder so the project runs offline and in CI with no downloads.
Both return L2-normalized vectors, so a dot product is the cosine similarity.
"""
from __future__ import annotations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .text import normalize

ST_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class TfidfEncoder:
    name = "tfidf-char"
    default_threshold = 0.35   # TF-IDF similarities are lower than transformer ones

    def __init__(self) -> None:
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)

    def fit(self, texts: list[str]) -> "TfidfEncoder":
        self._vec.fit([normalize(t) for t in texts])
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        m = self._vec.transform([normalize(t) for t in texts]).toarray()
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(norms == 0, 1, norms)


class SentenceTransformerEncoder:
    name = "sentence-transformer"
    default_threshold = 0.70   # threshold used in the thesis

    def __init__(self, model: str = ST_MODEL) -> None:
        from sentence_transformers import SentenceTransformer  # optional dependency

        self._model = SentenceTransformer(model)
        self.name = f"sentence-transformer ({model.split('/')[-1]})"

    def fit(self, texts: list[str]) -> "SentenceTransformerEncoder":
        return self  # pretrained; nothing to fit

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True))


def make_encoder(kind: str = "auto"):
    """'auto' tries the Sentence-Transformer and falls back to TF-IDF."""
    if kind in ("auto", "st"):
        try:
            return SentenceTransformerEncoder()
        except Exception:  # package or model not available
            if kind == "st":
                raise
    return TfidfEncoder()
