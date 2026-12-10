"""M4 — Evaluation harness.

Computes, per LLM mode (rules / local / lab), over 3 repeated runs:
  * intent accuracy and slot F1 on eval/labelled_utterances.jsonl
  * task completion on tests/scenarios/use_cases.json
  * numeric-consistency rate (RupeeGuard pass rate over all replies)
  * clarification correctness on ambiguous inputs
  * turn latency p50 / p95
Writes eval/results/<mode>_<timestamp>.json and a markdown summary for the report.
Run: python eval/run_eval.py --mode rules --repeats 3
"""
if __name__ == "__main__":
    raise SystemExit("M4: implement evaluation harness")
