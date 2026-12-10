# AI assistance log

Each row is a dated record. Test counts are the counts on that date; later rows supersede them.

The brief requires meaningful AI assistance to be disclosed. Each member adds a row
whenever AI generated or substantially shaped code, tests or text. Every member must be
able to explain and reproduce anything listed under their name.

| Date | Member | Tool / model | What it produced or shaped | What the member changed or verified |
|---|---|---|---|---|
| 2026-12-08 | Vinay (M2) | Claude (claude.ai) | Initial project plan, `contracts.py`, seed data, expected-number fixtures, test scaffolding, D1 draft, setup script and lab notebook | Fixture arithmetic checked by an automated test and independently recomputed by a peer reviewer; Vinay to re-check by hand before the walkthrough |
| 2026-12-09 | Vinay (M2) | Claude (claude.ai) | Fixed `date` type shadowing in contracts; strict money type; single source for defaults; regenerated stale seed JSON; added regression and acceptance tests (year inference, negative amounts, guard parsing, E7) | Bug found by peer review; fix and tests verified with a clean-venv run (23 passed, 26 skipped) |
| 2026-12-08 to 2026-12-09 | Vinay (M2) | TODO: name the peer reviewer's AI tool | Three review rounds of the foundation: found the `date` shadowing bug, the derived-number guard gap, lax balances and config issues | Each finding checked and either fixed with a test or rejected with a reason |
| 2026-12-09 | Vinay (M2) | Claude (claude.ai) | `shortfall_to_min_inr`, `ResponsePlan.suggestions`, strict balances, `LLM_MODE` validation, `LLM_API_KEY` setting, repo-root DB path, guard tests | Tests run: 29 passed, 28 skipped |
| 2026-12-09 | Vinay (M2) | Claude (claude.ai) + TODO: reviewer's AI tool | Fourth review round: fail-safe guard default and independent guard check in scenario tests; RupeeGuard scope (amounts only, by magnitude); deterministic suggestion rule; ChatApp contract; strict non-negative minimum and week counts; API key hidden from repr; unknown-expectation-key check | Tests run: 38 passed, 36 skipped. Commit: TODO add hash after first push |
| 2026-12-09 | Vinay (M2) | Claude (claude.ai) + TODO: reviewer's AI tool | Fifth review round: `Intent.PROVIDE_INFO` and pending-question rules; `choice_index`; `find()` matching semantics; guard counts bare 4+ digit numbers and requires the same amount sequence for LLM phrasing; `chat()` test; seed and fixtures relabelled as shared foundation; report sections split | Tests run: 43 passed, 52 skipped. Commit: TODO add hash after first push |
| 2026-12-09 | Vinay (M2) | Claude (claude.ai) + TODO: reviewer's AI tool | Sixth review round: M1 entity rules (name-only counterparty, direction inference, "make it" is an update); off-script confirmation rule and E8; magnitude-based sequence rule; corrected label; labelled-file format test | Tests run: 44 passed, 63 skipped. Commit: TODO add hash after first push |
