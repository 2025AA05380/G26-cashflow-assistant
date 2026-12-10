# M4 — Responses, numeric guard, UI and evaluation

**Your files:** `src/cashflow/response/__init__.py`, `src/cashflow/ui/streamlit_app.py`, `chat.py`, `eval/run_eval.py`, `scripts/make_transcripts.py`, `tests/unit/test_response.py`, `README.md`, `notebooks/lab_launch.ipynb`

**What it does:** It writes every reply from templates using only numbers from the forecast engine, in Indian format (₹2,51,500). The **RupeeGuard** re-reads every reply and rejects any rupee amount not present in the engine's plan, which is how we prove "no invented numbers". It also provides the Streamlit chat UI with a forecast chart, the CLI, and the evaluation harness (intent accuracy, slot F1, task completion, guard pass rate, latency over 3 runs).

**Design decision to explain:** templates rather than letting an LLM write numbers. The guard compares by magnitude, so "drops by ₹12,000" matches a delta of –12,000. Limitation: an allow-list can't detect swapped before and after values, which is why templates format from named fields.

**Challenge you resolved:** the guard rejected a *correct* error reply because it echoed the user's "-5000" back. Fix: error messages never echo user numbers (scenario E2 now passes). Also "INV-101" and "2027" must not count as amounts (identifier and year rules).

**Run in the video:**
```
streamlit run src/cashflow/ui/streamlit_app.py      (show UC1: "Forecast my cash for the next 8 weeks" then "2.4 lakh")
python -m pytest -q tests/unit/test_response.py tests/scenarios
python eval/run_eval.py --mode rules --repeats 3
```
**AI_USAGE.md row:** `| <date> | <your name> (M4) | Claude (claude.ai) | Responder, numeric guard, Streamlit UI, eval harness | Reviewed, ran tests and UI, can explain the guard |`
