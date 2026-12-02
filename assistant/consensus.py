"""Consensus between the neural classifier, the ontology rules and the LLM arbiter.

Decision order (every step is written to the trace so the answer is auditable):

1. Neural score >= threshold and the rules agree (or are silent)  -> accept.
2. Otherwise build a short candidate list (neural top-3 + rule votes) and ask the LLM
   arbiter to pick one; accept only an answer from that list.
3. Without an arbiter: accept a single explicit rule vote when the neural model is unsure
   or also ranks it in its top-3. Otherwise do not guess; ask the user to clarify.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .classifier import Prediction


@dataclass
class Decision:
    intent: str | None
    method: str                      # neural+rules | neural | llm-arbiter | rules | clarify
    candidates: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)


def decide(pred: Prediction, votes: list[str], threshold: float,
           descriptions: dict[str, str], arbiter=None, question: str = "") -> Decision:
    trace = [
        f"neural: {pred.intent} (score {pred.score:.2f}, threshold {threshold:.2f})",
        f"rules: {', '.join(votes) if votes else 'no cue matched'}",
    ]
    top3 = [name for name, _ in pred.ranking[:3]]

    if pred.confident(threshold) and (not votes or pred.intent in votes):
        method = "neural+rules" if votes else "neural"
        trace.append(f"consensus: accepted '{pred.intent}' ({method})")
        return Decision(pred.intent, method, top3, trace)

    candidates = list(dict.fromkeys(top3 + votes))
    reason = "low neural confidence" if not pred.confident(threshold) else "neural and rules disagree"
    trace.append(f"consensus: {reason}; candidates = {candidates}")

    if arbiter is not None and arbiter.available():
        choice, raw = arbiter.choose(question, {c: descriptions[c] for c in candidates})
        trace.append(f"llm ({arbiter.name}) raw answer: {raw!r}")
        if choice:
            trace.append(f"consensus: accepted '{choice}' (validated LLM choice)")
            return Decision(choice, "llm-arbiter", candidates, trace)
        trace.append("llm answer rejected: not one of the candidates")
    else:
        trace.append("llm arbiter not available")

    if len(votes) == 1 and (votes[0] in top3 or not pred.confident(threshold)):
        why = "in neural top-3" if votes[0] in top3 else "neural model unsure"
        trace.append(f"consensus: accepted '{votes[0]}' (single explicit rule, {why})")
        return Decision(votes[0], "rules", candidates, trace)

    trace.append("consensus: no safe decision; asking the user to clarify")
    return Decision(None, "clarify", candidates, trace)
