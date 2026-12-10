# M1 — NLU (understanding the user)

**Your files:** `src/cashflow/nlu/__init__.py`, `normalize.py`, `rules.py`, `llm.py`, `tests/unit/test_nlu_rules.py`, `eval/labelled_utterances.jsonl`, `eval/heldout_utterances.jsonl`

**What it does:** It turns a message into an intent (add, update, forecast and so on) plus details: amount, date, name, direction, recurrence. It understands Indian amounts (50k, 2.4 lakh, 1.2 crore, 2,50,000) and dates relative to a fixed demo date. There are two modes: `rules` (regex, no AI, used by tests) and `lab`/`local` (an LLM via Ollama labels the intent, with a fallback to rules if its JSON is invalid).


**Design decision to explain:** dates are removed from the text *before* amounts are read, so "on the 5th" or "4 Jan" can never become an amount. Even in LLM mode, numbers come from our own code, never from the LLM.

**Challenge you resolved:** "Hotel Lumbini will pay on 4 Jan, not 8 Jan" contains two dates. Fix: a date right after "not" is ignored (`extract_date`). Also "4 Jan" after Dec 2026 must become 2027 (year inference).

**Run in the video:**
```
python -m pytest -q tests/unit/test_nlu_rules.py tests/contract/test_module_contracts.py -k m1
python eval/run_eval.py --mode rules --repeats 3
```
**Before submission (15 min):** write 15 NEW sentences in `eval/heldout_utterances.jsonl` *without looking at rules.py* (same format as the labelled file), then run `python eval/run_eval.py --data eval/heldout_utterances.jsonl`. Report that honest number. The 100% on the dev set is expected, because those sentences were written alongside the rules.

**AI_USAGE.md row:** `Lochan Gadde (M1) | Claude (claude.ai) | Used for understanding NLU concepts, clarifying implementation logic, exploring regex-based intent classification, troubleshooting issues, and interpreting test results | Worked on the M1 module(NLU) with AI assistance for technical clarification and troubleshooting, worked on unit and contract test cases, validated module behaviour, analysed test results, and prepared held-out evaluation examples`