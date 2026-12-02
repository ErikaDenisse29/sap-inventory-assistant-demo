# Evaluation results (synthetic demo data)

Encoder: `tfidf-char` · threshold: 0.35 · training examples: 80 · independent test questions: 60

Leakage check: passed (no test question duplicates or near-duplicates a training example, before or after entity masking).

| model                             |   accuracy |   macro_f1 |
|:----------------------------------|-----------:|-----------:|
| Rules only (single cue match)     |      0.783 |      0.866 |
| Neural classifier only (top-1)    |      0.883 |      0.883 |
| Neuro-symbolic consensus (no LLM) |      0.95  |      0.956 |

Without the LLM arbiter, the system asked for clarification on 1.7% of the test questions instead of guessing; those count as errors above.

## Leave-one-out threshold sweep (ontology examples)

Each example is classified by a model trained on all the others. Coverage is the share of questions accepted at that threshold; precision is accuracy on the accepted ones.

|   threshold |   coverage |   precision_when_accepted |
|------------:|-----------:|--------------------------:|
|        0.2  |      0.988 |                     0.506 |
|        0.25 |      0.988 |                     0.506 |
|        0.3  |      0.963 |                     0.519 |
|        0.35 |      0.912 |                     0.521 |
|        0.4  |      0.812 |                     0.508 |
|        0.45 |      0.738 |                     0.508 |
|        0.5  |      0.562 |                     0.489 |
|        0.55 |      0.338 |                     0.556 |
|        0.6  |      0.15  |                     0.667 |
|        0.65 |      0.113 |                     0.889 |
|        0.7  |      0.1   |                     0.875 |
|        0.75 |      0.037 |                     1     |
|        0.8  |      0.037 |                     1     |
|        0.85 |      0.037 |                     1     |
|        0.9  |      0.025 |                     1     |

## Misclassified test questions

| question                         | intent       | predicted    | method       |
|:---------------------------------|:-------------|:-------------|:-------------|
| qué se agotó en Parral           | faltantes    | mas_vendidos | neural       |
| artículos sin stock en Chihuahua | faltantes    | (ninguna)    | clarify      |
| stock apartado de Sol del Norte  | comprometido | existencias  | neural+rules |

> These numbers come from the synthetic demo and are not the thesis results.
