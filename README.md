# SAP Inventory Assistant — neuro-symbolic NLP demo

![tests](https://github.com/ErikaDenisse29/sap-inventory-assistant-demo/actions/workflows/tests.yml/badge.svg)

Ask inventory questions in plain Spanish ("*dame lo faltante en Juárez*") and get a verified
report from an SAP Business One–style database, without the system ever writing free-form SQL.

This repository is a public, independent re-implementation of the architecture I designed for
my MSc thesis in Artificial Intelligence & Data Analytics (UACJ, 2026). The production system
was built for a food distributor in Ciudad Juárez, which owns its code and data, so **everything
here runs on synthetic data** that mimics the SAP Business One schema (`OITM`, `OITW`, `OWHS`,
`OBTN`, `OINV`, `OINC`…). No real company data is included.

![Dashboard](docs/dashboard.png)

## Thesis results (production system)

| | |
|---|---|
| Accuracy on 84 independent test queries | **83.3 %** (macro F1 0.83) |
| Neural classifier alone / TF-IDF baseline | 79.8 % / 71 % |
| Validation | One month on live SAP production data, read-only |
| Adoption | In daily use by 5 staff in billing & inventory |
| Recognition | 1st place, Engineering (Master's), 12th International Meeting of Young Researchers in the State of Chihuahua, 2026 |

## How it works

```mermaid
flowchart LR
    Q["Question in Spanish"] --> M["Entity masking<br/>brand · line · branch · code"]
    M --> N["Neural layer<br/>sentence embeddings + cosine similarity"]
    Q --> R["Symbolic layer<br/>ontology rules (cues)"]
    N --> C{"Consensus"}
    R --> C
    C -- "agree / confident" --> I["Intent"]
    C -- "unsure or disagree" --> L["LLM arbiter<br/>Mistral 7B via Ollama<br/>picks from a closed list"]
    L -- "validated choice" --> I
    L -- "invalid / unavailable" --> X["Ask the user to clarify"]
    Q --> E["Entity extraction<br/>gazetteer built from the ERP"]
    I --> V["Verified query catalog<br/>(stored-procedure style)"]
    E --> V
    V --> D[("SAP B1 schema<br/>read-only")]
    D --> O["Table · dashboard · Excel report · audit trace"]
```

Design principles carried over from the thesis:

- **No free-form SQL.** The only executable SQL lives in [`assistant/queries.py`](assistant/queries.py),
  a catalog of fixed, parameterized queries. The LLM can only choose an intent name from a closed
  list, and its answer is validated before use.
- **Read-only by construction.** The database is opened in read-only mode, the equivalent of a
  read-only SAP user.
- **Only real values reach a query.** Brands, product lines, item codes and branches are matched
  against a gazetteer built from the database itself.
- **Auditable and deterministic.** Every answer carries a trace (neural score, rule votes,
  consensus decision, query and parameters), which is also written to the Excel report. The same
  question returns the same report regardless of who asks.
- **Don't guess.** When the components disagree and the arbiter cannot settle it, the assistant
  asks for clarification instead of answering the wrong question.

The intents and their natural-language rules live in [`assistant/ontology.yaml`](assistant/ontology.yaml).
In the thesis, intents came from interviews with the end users; this demo ships 10 representative ones
(stock, shortages, surplus, expiring and expired batches, sales by channel, top sellers, count
differences, committed stock, and goods in transit).

## Quick start

```bash
git clone https://github.com/ErikaDenisse29/sap-inventory-assistant-demo.git
cd sap-inventory-assistant-demo
pip install -r requirements.txt

python data/generate_synthetic_sap.py          # build the synthetic SAP B1 database
python cli.py "dame lo faltante en Juárez"     # ask from the terminal
python app.py                                  # dashboard at http://127.0.0.1:8050
pytest -q                                      # 28 tests
```

Optional components, used automatically when available:

- **Sentence-Transformers** (`pip install sentence-transformers`): multilingual MiniLM encoder with the
  thesis threshold of 0.70. Without it, a character n-gram TF-IDF encoder is used so the demo runs
  offline.
- **Mistral 7B** through [Ollama](https://ollama.com) (`ollama pull mistral`): the LLM arbiter. Without it,
  the consensus falls back to rules or asks the user to clarify.

Example questions: *qué vence en las próximas 2 semanas en Chihuahua* · *diferencias de la marca Valle
Dorado en Juárez* · *top 5 de lo más vendido de lácteos* · *qué tenemos comprometido en Parral* ·
*cuánto hay del código JU0001*.

## Evaluation on the synthetic demo

`python eval/evaluate.py` scores 60 hand-written test questions that do not overlap the training
examples (the script checks for leakage before and after entity masking and refuses to report metrics
otherwise). With the offline TF-IDF encoder and no LLM:

| Model | Accuracy | Macro F1 |
|---|---|---|
| Rules only (single cue match) | 0.783 | 0.866 |
| Neural classifier only (top-1) | 0.883 | 0.883 |
| **Neuro-symbolic consensus** | **0.950** | **0.956** |

As in the thesis, the combination beats each component on its own. These numbers come from synthetic
data and a small test set; they illustrate the method and are not the thesis results. The full report,
including a leave-one-out sweep of the confidence threshold and the misclassified questions, is in
[`eval/results.md`](eval/results.md).

## Project structure

```
assistant/
  ontology.yaml     intents, natural-language rules, examples, query mapping
  queries.py        verified query catalog + read-only connection
  encoder.py        Sentence-Transformer or TF-IDF fallback
  classifier.py     similarity-based intent classifier
  entities.py       gazetteer, entity masking and extraction
  arbiter.py        Mistral/Ollama arbiter with output validation
  consensus.py      decision logic and audit trace
  engine.py         end-to-end pipeline
  reports.py        Excel report with chart and trace sheet
data/               synthetic SAP B1 generator
eval/               independent test set and evaluation script
tests/              pytest suite
app.py · cli.py     dashboard and command-line interface
```

## Limitations and next steps

- Voice queries (local speech-to-text) from the production system are not included here.
- The evaluation set is small. Following my thesis committee's feedback, the next step is a larger,
  percentage-based split and a leave-one-out calibration of the threshold on the Sentence-Transformer
  encoder.
- SQLite stands in for SQL Server; in production the catalog maps to audited stored procedures.

## Author

**Erika Denisse Montañez Valdivia** — MSc in Artificial Intelligence & Data Analytics, UACJ.
Application developer (SQL, ETL, data analysis) in logistics and customs since 2016.
[GitHub](https://github.com/ErikaDenisse29) · erikadmv29@gmail.com

---

**Resumen en español.** Demo pública de mi tesis de maestría: un asistente neuro-simbólico que
responde preguntas de inventario en español sobre una base con esquema de SAP Business One, sin generar
SQL libre. Usa datos sintéticos porque el sistema en producción y sus datos pertenecen a la empresa
donde se implementó.

Licensed under the [MIT License](LICENSE).
