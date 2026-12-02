"""Load the business ontology and apply its symbolic rules."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .queries import CATALOG
from .text import contains_phrase, normalize

DEFAULT_PATH = Path(__file__).with_name("ontology.yaml")


@dataclass
class Intent:
    name: str
    description: str
    rule: str
    cues: list[str]
    query: str
    examples: list[str] = field(default_factory=list)


@dataclass
class Ontology:
    intents: dict[str, Intent]
    defaults: dict
    warehouse_aliases: dict[str, list[str]]

    @classmethod
    def load(cls, path: str | Path = DEFAULT_PATH) -> "Ontology":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        intents = {name: Intent(name=name, **spec) for name, spec in raw["intents"].items()}
        onto = cls(intents, raw.get("defaults", {}), raw.get("warehouse_aliases", {}))
        onto.validate()
        return onto

    def validate(self) -> None:
        """Every intent must point at a verified query; fail fast otherwise."""
        for intent in self.intents.values():
            if intent.query not in CATALOG:
                raise ValueError(f"Intent '{intent.name}' points to unknown query '{intent.query}'")

    def rule_votes(self, question: str) -> list[str]:
        """Symbolic layer: intents whose natural-language cues appear in the question."""
        q = normalize(question)
        return [name for name, it in self.intents.items() if any(contains_phrase(q, c) for c in it.cues)]

    def training_pairs(self) -> tuple[list[str], list[str]]:
        texts, labels = [], []
        for name, it in self.intents.items():
            texts.extend(it.examples)
            labels.extend([name] * len(it.examples))
        return texts, labels
