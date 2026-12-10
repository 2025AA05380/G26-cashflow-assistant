# Small Business Cash-Flow Assistant — Group 26

A task-oriented conversational assistant that builds and revises a short-term cash forecast for a small business (synthetic data: *Chai & Crumbs Bakery*). It carries context across turns, asks for missing details, confirms corrections before applying them, and shows how each change moves the forecast.

Course: Conversational AI (S1-26_AIMLCZG521), Phase I. Release tag: `assignment-1`.

## Design in one paragraph

An NLU layer turns each message into a validated intent plus entities (`NLUResult`). It uses either rules (regex and dateparser) or a local LLM through an OpenAI-compatible API, with a fallback to rules. A deterministic dialogue manager tracks the conversation state and decides what to ask or do. A pure-Python forecast engine computes every number, and SQLite persists the ledger, its versions and the sessions. A response generator writes the reply, and a numeric guard rejects any reply containing a number the engine did not produce. All interfaces are defined in `src/cashflow/contracts.py`.

## Quick start (local, no GPU, no LLM)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: py -3.12 -m venv .venv  then  .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # LLM_MODE=rules by default
python data/seed.py                                 # writes data/seed_ledger.json
PYTHONPATH=src python -m cashflow.store.init_db     # creates SQLite (idempotent)
python -m pytest -q                                 # tests
python chat.py                                      # chat in the terminal
streamlit run src/cashflow/ui/streamlit_app.py      # web UI with chart
python eval/run_eval.py --mode rules --repeats 3    # metrics
python scripts/make_transcripts.py                  # regenerate transcripts
```

## LLM modes

| `LLM_MODE` | Uses | When |
|---|---|---|
| `rules` | Regex and dateparser only | Default; all tests; no GPU |
| `local` | Ollama on your laptop (`qwen2.5:3b`) | Development |
| `lab` | Ollama on the Prayogshala GPU | Verification runs, evaluation numbers, screenshots |

Temperature is 0. The exact model tag and digest are recorded in `docs/lab_dryrun.md`.

## Prayogshala

Open `notebooks/lab_launch.ipynb` and run the cells in order. Services are started **from the notebook**, because terminal and `nohup` jobs don't count as activity and the session ends after 15 idle minutes. Push to GitHub before stopping, because the pod is deleted on stop.

## Reproducibility

- Pinned versions are in `requirements.txt`. `logs/env.txt` records `pip freeze` and the Python version.
- `REFERENCE_DATE=2026-12-01` fixes "today" for the demo and tests.
- The seed data is hand-specified. Expected numbers are in `tests/fixtures/expected_forecasts.json`.
- Evaluation runs are repeated 3 times per mode: `python eval/run_eval.py --mode lab --repeats 3`.

## Repository map

| Path | Owner | Contents |
|---|---|---|
| `src/cashflow/contracts.py`, `config.py`, `app.py` | Shared (changes need all approvals) | Interfaces, settings, wiring |
| `src/cashflow/nlu/` | M1 | LLM adapter, rules NLU, normalizer |
| `src/cashflow/dialogue/` | M2 | Dialogue manager |
| `src/cashflow/forecast/`, `store/` | M3 | Forecast engine, SQLite |
| `data/seed.py`, `tests/fixtures/` | Shared foundation (M2) | Synthetic ledger, expected numbers |
| `src/cashflow/response/`, `ui/`, `eval/` | M4 | Responder, numeric guard, UI, evaluation harness |
| `tests/` | Each owner for their module; M4 for scenarios | Contract, unit, scenario and edge tests |
| `docs/` | All | D1, diagrams, transcripts, screenshots, lab log |

See `CONTRIBUTING.md` for the workflow and `AI_USAGE.md` for the AI disclosure.
