"""60-email classification evaluation harness for MailSquish.

Usage:
    cd backend
    python -m evals.run_eval --mode offline   # CI-safe deterministic heuristic run
    python -m evals.run_eval --mode live      # Runs against configured Groq/Gemini/Cloudflare keys
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Dict, List

# Allow running from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, get_settings
from app.db import InMemoryDemoStore
from app.llm_router import LLMRouter
from app.pipeline import process_email_pipeline
from app.schemas import EmailPayload

LABELS = ("urgent", "interesting", "useless")


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


async def run_evaluation(mode: str, limit: int = 60) -> Dict:
    dataset_path = Path(__file__).resolve().parent / "dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))[:limit]

    if mode == "offline":
        settings = Settings(
            app_env="eval",
            demo_mode=True,
            use_in_memory_demo_store=True,
            groq_api_key="",
            gemini_api_key="",
            cloudflare_account_id="",
            cloudflare_api_token="",
        )
    else:
        base = get_settings()
        settings = base.model_copy(
            update={"demo_mode": True, "use_in_memory_demo_store": True}
        )

    store = InMemoryDemoStore()
    user = await store.create_user(
        email="candidate@company.com",
        interests_prompt="Job interviews, offer letters, coding assessments, bank alerts, OTPs, flight updates, direct colleague deadlines.",
    )
    user = await store.update_user_settings(
        user["id"],
        {
            "work_domain": "company.com, college.edu",
            "keyword_boosters": ["interview", "offer letter", "otp", "deadline"],
            "safe_mode": True,
        },
    )
    router = LLMRouter(settings=settings, store=store)

    confusion: Dict[str, Dict[str, int]] = {
        truth: {pred: 0 for pred in LABELS} for truth in LABELS
    }
    latencies_ms: List[float] = []
    stage1_hits = 0
    mismatches: List[Dict] = []
    provider_counts: Dict[str, int] = {}

    for item in dataset:
        email = EmailPayload(
            gmail_message_id=f"eval-{item['id']}",
            sender=item["sender"],
            subject=item["subject"],
            body_html=item.get("body_html", ""),
            headers=item.get("headers", {}),
        )
        t0 = time.perf_counter()
        result = await process_email_pipeline(
            email=email,
            user=user,
            job_id=None,
            store=store,
            llm_router=router,
            settings=settings,
            dry_run=True,
        )
        # Re-run stage info cleanly using non-dry-run for exact stage_resolved & provider stats
        saved = await process_email_pipeline(
            email=email,
            user=user,
            job_id=None,
            store=store,
            llm_router=router,
            settings=settings,
            dry_run=False,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        truth = item["label"]
        pred = saved["bucket"]
        if pred == "uncertain":
            pred = "interesting"
        confusion[truth][pred] += 1

        if saved["stage_resolved"] == "stage1":
            stage1_hits += 1
        else:
            prov = saved.get("llm_provider") or "unknown"
            provider_counts[prov] = provider_counts.get(prov, 0) + 1

        if pred != truth:
            mismatches.append(
                {
                    "id": item["id"],
                    "tag": item.get("tag"),
                    "truth": truth,
                    "pred": pred,
                    "stage": saved["stage_resolved"],
                    "subject": item["subject"],
                }
            )
        del result

    # Per-class precision, recall, F1
    metrics = {}
    for cls in LABELS:
        tp = confusion[cls][cls]
        fp = sum(confusion[t][cls] for t in LABELS if t != cls)
        fn = sum(confusion[cls][p] for p in LABELS if p != cls)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        metrics[cls] = {"precision": prec, "recall": rec, "f1": f1}

    macro_f1 = sum(m["f1"] for m in metrics.values()) / len(LABELS)
    total = len(dataset)
    correct = sum(confusion[c][c] for c in LABELS)
    report = {
        "mode": mode,
        "total": total,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "urgent_recall": round(metrics["urgent"]["recall"], 4),
        "useless_precision": round(metrics["useless"]["precision"], 4),
        "macro_f1": round(macro_f1, 4),
        "stage1_hit_rate": round(stage1_hits / total, 4) if total else 0.0,
        "p50_latency_ms": round(_percentile(latencies_ms, 50), 1),
        "p95_latency_ms": round(_percentile(latencies_ms, 95), 1),
        "providers": provider_counts,
        "confusion_matrix": confusion,
        "mismatches": mismatches,
    }
    return report


def _print_scorecard(report: Dict) -> None:
    print(f"=== MailSquish Eval Scorecard (mode={report['mode']}, n={report['total']}) ===")
    print(f"Accuracy          : {report['accuracy'] * 100:.1f}%")
    print(f"Urgent Recall     : {report['urgent_recall'] * 100:.1f}%")
    print(f"Useless Precision : {report['useless_precision'] * 100:.1f}%")
    print(f"Macro F1          : {report['macro_f1'] * 100:.1f}%")
    print(f"Stage 1 Hit Rate  : {report['stage1_hit_rate'] * 100:.1f}%")
    print(f"Latency p50 / p95 : {report['p50_latency_ms']}ms / {report['p95_latency_ms']}ms")
    print(f"Providers used    : {report['providers']}")
    print("\nConfusion Matrix (rows=truth, cols=pred):")
    print(f"{'truth/pred':>12} {'urgent':>10} {'interesting':>12} {'useless':>10}")
    for truth in LABELS:
        row = report["confusion_matrix"][truth]
        print(f"{truth:>12} {row['urgent']:>10} {row['interesting']:>12} {row['useless']:>10}")
    if report["mismatches"]:
        print(f"\nMismatches ({len(report['mismatches'])}):")
        for m in report["mismatches"][:15]:
            print(f"  - [{m['id']}] {m['truth']} -> {m['pred']} ({m['stage']}) | {m['subject']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--limit", type=int, default=60)
    args = parser.parse_args()
    report = asyncio.run(run_evaluation(mode=args.mode, limit=args.limit))
    _print_scorecard(report)


if __name__ == "__main__":
    main()
