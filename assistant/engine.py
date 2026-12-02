"""End-to-end pipeline: question -> intent -> parameters -> verified query -> result."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .arbiter import OllamaArbiter
from .classifier import IntentClassifier
from .consensus import Decision, decide
from .encoder import make_encoder
from .entities import Gazetteer, extract, mask
from .ontology import Ontology
from .queries import CATALOG, run

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "sap_demo.db"


@dataclass
class Answer:
    question: str
    decision: Decision
    params: dict = field(default_factory=dict)
    query: str | None = None
    title: str | None = None
    data: pd.DataFrame | None = None

    @property
    def ok(self) -> bool:
        return self.data is not None

    def clarification(self) -> str:
        options = ", ".join(self.decision.candidates)
        return f"No estoy segura de qué consulta necesitas. ¿Te refieres a alguna de estas? {options}"


class InventoryAssistant:
    def __init__(self, db_path: str | Path = DEFAULT_DB, encoder: str = "auto",
                 threshold: float | None = None, use_llm: bool = True,
                 today: str | None = None) -> None:
        self.db_path = Path(db_path)
        self.today = today
        if not self.db_path.exists() and self.db_path == DEFAULT_DB:
            from data.generate_synthetic_sap import build  # first run: create the demo data
            build(self.db_path)
        self.ontology = Ontology.load()
        self.gazetteer = Gazetteer.from_db(self.db_path, self.ontology.warehouse_aliases)
        texts, labels = self.ontology.training_pairs()
        self.classifier = IntentClassifier(make_encoder(encoder), threshold)
        self.classifier.fit([mask(t, self.gazetteer) for t in texts], labels)
        self.arbiter = OllamaArbiter() if use_llm else None

    @property
    def descriptions(self) -> dict[str, str]:
        return {n: it.description for n, it in self.ontology.intents.items()}

    def classify(self, question: str) -> Decision:
        pred = self.classifier.predict(mask(question, self.gazetteer))
        votes = self.ontology.rule_votes(question)
        return decide(pred, votes, self.classifier.threshold, self.descriptions,
                      self.arbiter, question)

    def ask(self, question: str) -> Answer:
        decision = self.classify(question)
        answer = Answer(question, decision)
        if decision.intent is None:
            return answer
        params = extract(question, self.gazetteer, self.ontology.defaults)
        params["today"] = self.today
        query = self.ontology.intents[decision.intent].query
        decision.trace.append(f"query: {query} params={ {k: v for k, v in params.items() if v} }")
        answer.params, answer.query = params, query
        answer.title = CATALOG[query].title
        answer.data = run(self.db_path, query, params)
        decision.trace.append(f"result: {len(answer.data)} rows")
        return answer
