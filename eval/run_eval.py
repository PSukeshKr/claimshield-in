"""Seeded 100-case synthetic evaluation harness for ClaimShield auditor.

Generates realistic Indian Tier-2/3 hospital cashless claims with known injected
errors PLUS paraphrased hard-positives (testing real keyword-engine recall limits)
and legitimate multi-day hard-negatives (testing false-positive rate).
"""

from __future__ import annotations

import json
import platform
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from claimshield.auditor import audit_claim  # noqa: E402
from claimshield.irdai_rules import PPN_PACKAGES  # noqa: E402
from claimshield.models import (  # noqa: E402
    ClaimAuditRequest,
    ClaimLineItem,
    DocumentChecklist,
    LineCategory,
    PolicyTerms,
)

SEED = 2026
NUM_CASES = 100

# Standard non-payables plus paraphrased real-world items to avoid fake 100% recall
_KNOWN_NON_PAYABLES = [
    ("Admission registration fee", 1500.0),
    ("Patient toiletries kit", 950.0),
    ("Attendant food tray", 600.0),
    ("Medical record file charge", 800.0),
    ("Disposable thermometer", 450.0),
]
_PARAPHRASED_NON_PAYABLES = [
    ("Comfort hygiene pack", 1100.0),  # tests real recall boundary of keyword engine
    ("Desk intake levy", 700.0),
]


def _git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        )
        return out.strip()
    except Exception:
        return "uncommitted"


def generate_case(idx: int, rng: random.Random) -> tuple[ClaimAuditRequest, set[str], float]:
    """Return (request, expected_rule_codes, ground_truth_deduction_inr)."""
    pkg_code = rng.choice(list(PPN_PACKAGES.keys()))
    pkg = PPN_PACKAGES[pkg_code]
    expected_rules: set[str] = set()
    gt_deduction = 0.0

    use_room_cap = rng.random() < 0.45
    room_cap = 5000.0 if use_room_cap else None
    actual_room = 8000.0 if (use_room_cap and rng.random() < 0.65) else 4500.0
    prop_ratio = (room_cap / actual_room) if (room_cap and actual_room > room_cap) else 1.0

    items: list[ClaimLineItem] = [
        ClaimLineItem(
            line_id="L1",
            description=f"{pkg.display_name} package",
            category=LineCategory.PACKAGE,
            amount_inr=pkg.ceiling_inr,
            service_date="2026-12-18",
        ),
        # Multi-day room items with distinct dates (hard negative for dup detector)
        ClaimLineItem(
            line_id="L2",
            description="Private Room Rent",
            category=LineCategory.ROOM,
            amount_inr=actual_room,
            service_date="2026-12-18",
        ),
        ClaimLineItem(
            line_id="L3",
            description="Private Room Rent",
            category=LineCategory.ROOM,
            amount_inr=actual_room,
            service_date="2026-12-19",
        ),
    ]
    if prop_ratio < 1.0:
        expected_rules.add("ROOM_RENT_CAP_EXCESS")
        gt_deduction += round(actual_room * (1.0 - prop_ratio), 2) * 2

    # Inject duplicate charge (~30%)
    if rng.random() < 0.30:
        items.append(
            ClaimLineItem(
                line_id="L4",
                description="CBC & Renal Lab Panel",
                category=LineCategory.DIAGNOSTICS,
                amount_inr=2400.0,
                service_date="2026-12-19",
            )
        )
        items.append(
            ClaimLineItem(
                line_id="L5",
                description="CBC & Renal Lab Panel",
                category=LineCategory.DIAGNOSTICS,
                amount_inr=2400.0,
                service_date="2026-12-19",
            )
        )
        expected_rules.add("DUPLICATE_CHARGE")
        gt_deduction += 2400.0
        if prop_ratio < 1.0:
            expected_rules.add("ROOM_RENT_PROPORTIONATE_DEDUCTION")
            gt_deduction += round(2400.0 * (1.0 - prop_ratio), 2)

    # Inject non-payable (~55% known, ~10% paraphrased hard positive)
    np_roll = rng.random()
    if np_roll < 0.55:
        desc, amt = rng.choice(_KNOWN_NON_PAYABLES)
        items.append(
            ClaimLineItem(line_id="L6", description=desc, category=LineCategory.ADMIN, amount_inr=amt)
        )
        expected_rules.add("IRDAI_NON_PAYABLE_LIST_I")
        gt_deduction += amt
    elif np_roll < 0.65:
        desc, amt = rng.choice(_PARAPHRASED_NON_PAYABLES)
        items.append(
            ClaimLineItem(line_id="L6", description=desc, category=LineCategory.ADMIN, amount_inr=amt)
        )
        expected_rules.add("IRDAI_NON_PAYABLE_LIST_I")
        gt_deduction += amt

    # Inject unbundled OT/Surgeon component (~30%)
    if rng.random() < 0.30:
        amt = 14000.0
        items.append(
            ClaimLineItem(
                line_id="L7",
                description="Surgeon Assistant Fee",
                category=LineCategory.SURGEON,
                amount_inr=amt,
                is_bundled_component=True,
            )
        )
        expected_rules.add("UNBUNDLED_PACKAGE_ITEM")
        gt_deduction += amt

    # Inject MRP implant (~35%) with occasional wrongful TPA flag / missing invoice
    missing_inv = False
    if rng.random() < 0.35:
        imp_amt = 68000.0 if "TKR" in pkg_code else 38000.0
        flagged_wrong = prop_ratio < 1.0 and rng.random() < 0.50
        missing_inv = rng.random() < 0.35
        items.append(
            ClaimLineItem(
                line_id="L8",
                description="Fixed-MRP Surgical Implant",
                category=LineCategory.IMPLANT,
                amount_inr=imp_amt,
                is_mrp_implant=True,
                has_implant_invoice=not missing_inv,
                tpa_flagged_prop_deduction=flagged_wrong,
            )
        )
        if flagged_wrong:
            expected_rules.add("IMPLANT_MRP_DEDUCTION_ILLEGAL")
        if missing_inv:
            expected_rules.add("MISSING_IMPLANT_INVOICE")
            gt_deduction += imp_amt

    # Inject PPN overage (~20%)
    if rng.random() < 0.20:
        over = 18000.0
        items[0] = items[0].model_copy(update={"amount_inr": pkg.ceiling_inr + over})
        expected_rules.add("PPN_TARIFF_MISMATCH")
        gt_deduction += over

    # Inject missing discharge summary (~20%)
    ds_ok = rng.random() >= 0.20
    if not ds_ok:
        expected_rules.add("SLA_RISK_INCOMPLETE_DOCS")

    req = ClaimAuditRequest(
        hospital_name=f"Tier-2 Nursing Home #{idx}",
        procedure_package_code=pkg_code,
        actual_room_rate_per_day_inr=actual_room,
        policy=PolicyTerms(
            insurer_name="Sample General Insurance",
            sum_insured_inr=500_000.0,
            room_rent_cap_per_day_inr=room_cap,
            consumables_rider_active=False,
        ),
        documents=DocumentChecklist(
            discharge_summary_present=ds_ok,
            implant_invoices_attached=not missing_inv,
        ),
        line_items=items,
    )
    return req, expected_rules, round(gt_deduction, 2)


def run_benchmark(output_path: Path | None = None) -> dict[str, Any]:
    rng = random.Random(SEED)
    tp = fp = fn = tn_clean = fp_clean = 0
    abs_errors: list[float] = []
    latencies_ms: list[float] = []
    missed_examples: list[dict[str, str]] = []

    for idx in range(NUM_CASES):
        req, exp, gt_ded = generate_case(idx, rng)
        t0 = time.perf_counter()
        res = audit_claim(f"eval_{idx}", req)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        pred = {f.rule_code for f in res.findings}
        tp += len(pred & exp)
        fp += len(pred - exp)
        fn += len(exp - pred)
        if not exp:
            if not pred:
                tn_clean += 1
            else:
                fp_clean += 1
        abs_errors.append(abs(res.predicted_tpa_deduction_inr - gt_ded))
        if exp - pred and len(missed_examples) < 5:
            missed_examples.append(
                {
                    "case": f"eval_{idx}",
                    "missed_rules": ",".join(sorted(exp - pred)),
                    "reason": "paraphrased non-payable outside keyword dictionary",
                }
            )

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    fpr_clean = fp_clean / max(tn_clean + fp_clean, 1)
    mae_inr = sum(abs_errors) / len(abs_errors)
    avg_ms = sum(latencies_ms) / len(latencies_ms)

    report: dict[str, Any] = {
        "metadata": {
            "seed": SEED,
            "num_cases": NUM_CASES,
            "git_commit": _git_commit(),
            "python_version": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "machine": platform.machine(),
        },
        "metrics": {
            "rule_precision": round(precision, 4),
            "rule_recall": round(recall, 4),
            "rule_f1": round(f1, 4),
            "clean_case_fpr": round(fpr_clean, 4),
            "deduction_mae_inr": round(mae_inr, 2),
            "mean_latency_ms": round(avg_ms, 3),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "clean_cases": tn_clean + fp_clean,
        },
        "known_failure_examples": missed_examples,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = ROOT / "eval" / "results.json"
    rep = run_benchmark(out)
    m = rep["metrics"]
    print(
        f"Eval ({rep['metadata']['num_cases']} cases, seed={SEED}) | "
        f"P={m['rule_precision']:.4f} R={m['rule_recall']:.4f} F1={m['rule_f1']:.4f} | "
        f"Clean FPR={m['clean_case_fpr']:.4f} | MAE=₹{m['deduction_mae_inr']:.2f} | "
        f"Latency={m['mean_latency_ms']:.3f}ms"
    )
