"""M4 — Evaluation harness.

Metrics per LLM mode, over N repeated runs:
  intent accuracy and slot F1 (eval/labelled_utterances.jsonl), scenario task completion
  (tests/scenarios/use_cases.json), numeric-guard pass rate over all replies, turn latency
  p50/p95. Writes eval/results/<mode>_<timestamp>.json and prints a markdown table.
Run:  python eval/run_eval.py --mode rules --repeats 3
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def slot_f1(gold: dict, pred: dict) -> tuple[int, int, int]:
    """Counts over ANNOTATED slots only (pred is restricted to keys present in gold).
    Extra slots the NLU finds but nobody labelled are not penalised: report this."""
    g = {(k, str(v).lower()) for k, v in gold.items()}
    p = {(k, str(v).lower()) for k, v in pred.items()}
    return len(g & p), len(p - g), len(g - p)


def run(mode: str, repeats: int, data: str = "eval/labelled_utterances.jsonl") -> dict:
    os.environ["LLM_MODE"] = mode
    from cashflow.app import build_app
    from cashflow.config import Settings
    from cashflow.contracts import DialogueStatus, SessionState
    from cashflow.nlu import build_nlu

    settings = Settings.from_env()
    rows = [json.loads(l) for l in (ROOT / data).read_text(encoding="utf-8").splitlines() if l.strip()]
    cases = json.loads((ROOT / "tests/scenarios/use_cases.json").read_text(encoding="utf-8"))
    all_cases = cases["use_cases"] + cases["edge_cases"]
    nlu = build_nlu(settings)
    runs = []
    for _ in range(repeats):
        correct, tp, fp, fn, lat = 0, 0, 0, 0, []
        for r in rows:
            s = SessionState(session_id="eval", status=DialogueStatus(r.get("session_status", "idle")))
            t0 = time.perf_counter()
            res = nlu.parse(r["text"], s)
            lat.append(time.perf_counter() - t0)
            correct += res.intent.value == r["intent"]
            pred = {k: v for k, v in res.entities.model_dump(mode="json", exclude_none=True).items()
                    if k in r["entities"]}
            a, b, c = slot_f1(r["entities"], pred)
            tp, fp, fn = tp + a, fp + b, fn + c
        os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
        app = build_app(Settings.from_env())
        done, replies, guard_ok = 0, 0, 0
        for case in all_cases:
            app.repo.reset()
            if case["preconditions"]:
                st = app.repo.load_session(case["id"])
                st.opening_balance_inr = case["preconditions"]["opening_balance_inr"]
                app.repo.save_session(st)
            ok = True
            for turn in case["turns"]:
                t0 = time.perf_counter()
                reply = app.chat(turn["user"], case["id"])
                lat.append(time.perf_counter() - t0)
                replies += 1
                guard_ok += reply.guard_passed
                ok &= reply.plan.kind.value == turn["expect"]["kind"]
            done += ok
        prec = tp / (tp + fp) if tp + fp else 0
        rec = tp / (tp + fn) if tp + fn else 0
        lat.sort()
        runs.append({"intent_accuracy": correct / len(rows),
                     "slot_f1": 2 * prec * rec / (prec + rec) if prec + rec else 0,
                     "task_completion": done / len(all_cases),
                     "guard_pass_rate": guard_ok / replies,
                     "latency_p50_ms": 1000 * lat[len(lat) // 2],
                     "latency_p95_ms": 1000 * lat[int(len(lat) * 0.95) - 1]})
    summary = {k: statistics.mean(r[k] for r in runs) for k in runs[0]}
    return {"mode": mode, "model": settings.llm_model if mode != "rules" else None,
            "repeats": repeats, "n_utterances": len(rows), "n_scenarios": len(all_cases),
            "runs": runs, "mean": summary}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="rules", choices=["rules", "local", "lab"])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--data", default="eval/labelled_utterances.jsonl",
                    help="labelled file; use eval/heldout_utterances.jsonl for unseen test data")
    a = ap.parse_args()
    result = run(a.mode, a.repeats, a.data)
    result["data"] = a.data
    out = ROOT / "eval/results"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{a.mode}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(result, indent=2))
    m = result["mean"]
    print(f"| Metric | {a.mode} (mean of {a.repeats}) |\n|---|---|")
    print(f"| Intent accuracy ({result['n_utterances']} utterances) | {m['intent_accuracy']:.1%} |")
    print(f"| Slot F1 (annotated slots) | {m['slot_f1']:.3f} |")
    print(f"| Task completion ({result['n_scenarios']} scenarios) | {m['task_completion']:.1%} |")
    print(f"| Numeric guard pass rate | {m['guard_pass_rate']:.1%} |")
    print(f"| Latency p50 / p95 (ms) | {m['latency_p50_ms']:.1f} / {m['latency_p95_ms']:.1f} |")
    print(f"\nData: {a.data}. Saved {path}")
