# M2 — Dialogue manager (Vinay)

**Your files:** `src/cashflow/dialogue/__init__.py`, `tests/unit/test_dialogue.py`, `docs/transcripts/all_scenarios.md` (plus the shared foundation you pushed first: contracts, config, app, seed, D1, tests)

**What it does:** It is the brain of each turn: load the session → NLU → decide → call the store and forecast engine → save the session → return a ResponsePlan. A state machine with 4 states: IDLE, COLLECTING_SLOTS (asking for missing details), AWAITING_CONFIRMATION (yes/no on an edit), CLARIFYING (which of several matches?).

**Design decisions to explain:**
1. Never guess. Two "Sharma" invoices → ask (UC4).
2. Edits need a preview and a "yes"; complete additions apply at once.
3. The opening balance is never assumed.
4. "make it 1.1 lakh" refers to the last item discussed (`last_referenced_tx_id`).

**Challenge you resolved:** in UC4 the user answers "the 50k one". That amount is a *selection*, not a new amount. If it were merged as a new value, the invoice would be changed to ₹50,000. Fix: in CLARIFYING, the answer only picks the candidate, and the original request continues (`_provide_info`). Second example: a new request during a yes/no preview discards the pending change instead of silently applying it.

**Run in the video:**
```
python chat.py     (run UC3: "Hotel Lumbini will pay on 4 Jan, not 8 Jan" → "yes" → "sorry, make it 1.1 lakh" → "yes")
python -m pytest -q tests/unit/test_dialogue.py tests/scenarios
```
