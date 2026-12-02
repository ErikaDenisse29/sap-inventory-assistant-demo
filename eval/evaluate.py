"""Evaluate the intent pipeline on an independent test set.

Reports:
  * a leakage check (no test question may duplicate or near-duplicate a training example),
  * accuracy and macro F1 for a rules-only baseline, the neural classifier alone and the
    full neuro-symbolic consensus,
  * a leave-one-out sweep of the confidence threshold on the ontology examples.

    python eval/evaluate.py --encoder tfidf        # offline, no downloads
    python eval/evaluate.py --encoder st           # with Sentence-Transformers installed
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assistant.classifier import IntentClassifier  # noqa: E402
from assistant.consensus import decide  # noqa: E402
from assistant.encoder import TfidfEncoder, make_encoder  # noqa: E402
from assistant.engine import DEFAULT_DB  # noqa: E402
from assistant.entities import Gazetteer, mask  # noqa: E402
from assistant.ontology import Ontology  # noqa: E402
from assistant.text import normalize  # noqa: E402

NONE = "(ninguna)"


def leakage_check(train: list[str], test: list[str], gaz: Gazetteer,
                  limit: float = 0.9) -> list[tuple[str, str, float]]:
    """Flag test questions that duplicate a training example, before or after masking."""
    enc = TfidfEncoder().fit(train + test)
    sims = enc.encode(test) @ enc.encode(train).T
    masked_train = {mask(t, gaz): t for t in train}
    hits = []
    for i, q in enumerate(test):
        j = int(np.argmax(sims[i]))
        if normalize(q) == normalize(train[j]) or sims[i, j] >= limit:
            hits.append((q, train[j], float(sims[i, j])))
        elif mask(q, gaz) in masked_train:
            hits.append((q, masked_train[mask(q, gaz)], 1.0))
    return hits


def scores(y_true, y_pred) -> tuple[float, float]:
    labels = sorted(set(y_true))
    return accuracy_score(y_true, y_pred), f1_score(y_true, y_pred, labels=labels,
                                                     average="macro", zero_division=0)


def loo_threshold_sweep(onto: Ontology, encoder_kind: str, gaz: Gazetteer) -> pd.DataFrame:
    texts, labels = onto.training_pairs()
    texts = [mask(t, gaz) for t in texts]
    rows = []
    preds = []
    for i in range(len(texts)):
        clf = IntentClassifier(make_encoder(encoder_kind))
        clf.fit(texts[:i] + texts[i + 1:], labels[:i] + labels[i + 1:])
        p = clf.predict(texts[i])
        preds.append((p.intent, p.score, labels[i]))
    for t in np.arange(0.20, 0.95, 0.05):
        accepted = [(pi, y) for pi, s, y in preds if s >= t]
        coverage = len(accepted) / len(preds)
        precision = np.mean([pi == y for pi, y in accepted]) if accepted else float("nan")
        rows.append({"threshold": round(t, 2), "coverage": round(coverage, 3),
                     "precision_when_accepted": round(precision, 3)})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", default="tfidf", choices=["auto", "st", "tfidf"])
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results.md")
    args = ap.parse_args()

    if not DEFAULT_DB.exists():
        from data.generate_synthetic_sap import build
        build(DEFAULT_DB)
    onto = Ontology.load()
    gaz = Gazetteer.from_db(DEFAULT_DB, onto.warehouse_aliases)
    train_x, train_y = onto.training_pairs()
    test = pd.read_csv(ROOT / "eval" / "test_queries.csv")

    leaks = leakage_check(train_x, test["question"].tolist(), gaz)
    if leaks:
        for q, t, s in leaks:
            print(f"LEAK: '{q}' ~ '{t}' ({s:.2f})")
        sys.exit("Test set overlaps with training examples; fix it before reporting metrics.")

    clf = IntentClassifier(make_encoder(args.encoder)).fit([mask(t, gaz) for t in train_x], train_y)
    desc = {n: it.description for n, it in onto.intents.items()}

    rules, neural, system, methods = [], [], [], []
    for q in test["question"]:
        votes = onto.rule_votes(q)
        rules.append(votes[0] if len(votes) == 1 else NONE)
        pred = clf.predict(mask(q, gaz))
        neural.append(pred.intent)
        d = decide(pred, votes, clf.threshold, desc, arbiter=None, question=q)
        system.append(d.intent or NONE)
        methods.append(d.method)

    y = test["intent"].tolist()
    table = pd.DataFrame(
        [("Rules only (single cue match)", *scores(y, rules)),
         ("Neural classifier only (top-1)", *scores(y, neural)),
         ("Neuro-symbolic consensus (no LLM)", *scores(y, system))],
        columns=["model", "accuracy", "macro_f1"]).round(3)
    clarify_rate = methods.count("clarify") / len(methods)
    sweep = loo_threshold_sweep(onto, args.encoder, gaz)

    errors = test.assign(predicted=system, method=methods)
    errors = errors[errors["intent"] != errors["predicted"]]

    report = [
        "# Evaluation results (synthetic demo data)",
        "",
        f"Encoder: `{clf.encoder.name}` · threshold: {clf.threshold:.2f} · "
        f"training examples: {len(train_x)} · independent test questions: {len(test)}",
        "",
        "Leakage check: passed (no test question duplicates or near-duplicates a training example, "
        "before or after entity masking).",
        "",
        table.to_markdown(index=False),
        "",
        f"Without the LLM arbiter, the system asked for clarification on {clarify_rate:.1%} of the "
        "test questions instead of guessing; those count as errors above.",
        "",
        "## Leave-one-out threshold sweep (ontology examples)",
        "",
        "Each example is classified by a model trained on all the others. Coverage is the share of "
        "questions accepted at that threshold; precision is accuracy on the accepted ones.",
        "",
        sweep.to_markdown(index=False),
        "",
        "## Misclassified test questions",
        "",
        errors.to_markdown(index=False) if len(errors) else "None.",
        "",
        "> These numbers come from the synthetic demo and are not the thesis results.",
    ]
    args.out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(table.to_string(index=False))
    print(f"clarification rate: {clarify_rate:.1%}\nreport written to {args.out}")


if __name__ == "__main__":
    main()
