# Team workflow — Group 26

## Ownership

Each member's 2 individual marks depend on owning, running and explaining their own module.

| Member | Module | Code | Tests | Report section and diagram | Data labelling |
|---|---|---|---|---|---|
| M1 | NLU and normalization | `src/cashflow/nlu/` | `tests/unit/test_nlu*.py`, M1 contract tests | NLU design, prompt and JSON schema, fallback; NLU flow diagram | 30 utterances in `eval/labelled_utterances.jsonl` |
| M2 (Vinay) | Dialogue manager and app wiring | `src/cashflow/dialogue/`, `src/cashflow/app.py` | `tests/unit/test_dialogue*.py` | Dialogue state design; state-machine diagram | — |
| M3 | Forecast engine and persistence | `forecast/`, `store/` (incl. idempotent `init_db` loading the seed) | M3 contract tests, `tests/unit/test_forecast*.py`, `test_store*.py` | Forecast logic and data model; ER and data-flow diagram | — |
| M4 | Responses, guard, UI, evaluation | `response/`, `ui/`, `eval/` | `tests/scenarios/`, `tests/unit/test_guard*.py` | Evaluation metrics and results, testing; final architecture diagram (redrawn from the code) | 30 utterances in `eval/labelled_utterances.jsonl` |

**Shared foundation (authored by M2, changes via PR):** `contracts.py`, `config.py`, `data/seed.py`, `data/seed_ledger.json`, `tests/fixtures/`, `tests/scenarios/use_cases.json`, `docs/D1_problem_definition.md`. The contribution matrix lists these as M2's foundation work, so the report, commits and video agree.

**Shared report sections, split so no one carries them alone:**
- Abstract and problem statement: M2
- Use cases, test results and transcripts: M4
- Limitations: each member writes the paragraph for their own module
- References, formatting and final PDF assembly: M1
- Contribution matrix: each member fills their own row

## Git rules

1. `main` is protected. Never push to it directly.
2. Branch per piece of work: `m1/rules-nlu`, `m3/forecast-engine`, and so on.
3. Commit from **your own GitHub account**, in small commits with clear messages. The commit history is evidence of ownership.
4. Open a pull request, have one other member review it, and merge only when `pytest` is green.
5. `contracts.py` is **frozen after the team walkthrough**: any change needs approval from all four members, and the pull request must say which module tests it affects.
6. Log AI help in `AI_USAGE.md` in the same pull request.
7. Final step: `git tag assignment-1 && git push origin assignment-1`, after a clean-clone run using the README.

## Definition of done for a module

- The module's contract tests pass. They no longer skip.
- It has unit tests for its own edge cases.
- Its docstrings explain the design choices.
- The owner can explain it, and change it live, without notes.
