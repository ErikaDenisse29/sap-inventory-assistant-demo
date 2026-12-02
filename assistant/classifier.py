"""Neural layer: similarity-based intent classifier.

Each intent is represented by the embeddings of its ontology examples. A question is scored
against every example (cosine similarity) and each intent keeps its best score (1-NN).
Scores below the threshold are treated as "not confident".
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Prediction:
    intent: str
    score: float
    ranking: list[tuple[str, float]]   # all intents, best first

    def confident(self, threshold: float) -> bool:
        return self.score >= threshold


class IntentClassifier:
    def __init__(self, encoder, threshold: float | None = None) -> None:
        self.encoder = encoder
        self.threshold = threshold if threshold is not None else encoder.default_threshold
        self._emb: np.ndarray | None = None
        self._labels: list[str] = []

    def fit(self, texts: list[str], labels: list[str]) -> "IntentClassifier":
        self.encoder.fit(texts)
        self._emb = self.encoder.encode(texts)
        self._labels = list(labels)
        return self

    def predict(self, question: str) -> Prediction:
        sims = self._emb @ self.encoder.encode([question])[0]
        best: dict[str, float] = {}
        for label, s in zip(self._labels, sims):
            best[label] = max(best.get(label, -1.0), float(s))
        ranking = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        return Prediction(ranking[0][0], ranking[0][1], ranking)
