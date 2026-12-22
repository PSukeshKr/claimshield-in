"""Tests for FHIR-R4 Bundle exporter and reproducible 100-case eval harness."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval.run_eval import run_benchmark

from claimshield.auditor import audit_claim
from claimshield.fhir_export import build_fhir_claim_bundle
from claimshield.models import ClaimAuditRequest, ClaimLineItem, LineCategory, PolicyTerms


def test_fhir_bundle_structure_and_tokenized_patient() -> None:
    req = ClaimAuditRequest(
        hospital_name="Demo Hospital",
        actual_room_rate_per_day_inr=4500.0,
        policy=PolicyTerms(insurer_name="Demo Insurer", sum_insured_inr=500_000.0),
        line_items=[
            ClaimLineItem(
                line_id="L1", description="TKR Package", category=LineCategory.PACKAGE, amount_inr=195_000.0
            )
        ],
    )
    audit = audit_claim("cs_1", req)
    bundle = build_fhir_claim_bundle(
        case_id="cs_1", patient_ref_hash="tok_deadbeef1234", req=req, audit=audit
    )
    assert bundle["resourceType"] == "Bundle"
    types = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert types == ["Patient", "Coverage", "Claim"]
    assert "prototype-not-nhcx-certified" in [t["code"] for t in bundle["meta"]["tag"]]
    claim = bundle["entry"][2]["resource"]
    assert claim["total"]["value"] == 195_000.0


def test_eval_benchmark_is_deterministic_and_high_f1() -> None:
    a = run_benchmark(None)
    b = run_benchmark(None)
    ma = {k: v for k, v in a["metrics"].items() if k != "mean_latency_ms"}
    mb = {k: v for k, v in b["metrics"].items() if k != "mean_latency_ms"}
    assert ma == mb
    m = a["metrics"]
    assert m["rule_precision"] >= 0.98
    assert m["rule_recall"] >= 0.90
    assert m["rule_f1"] >= 0.94
    assert m["clean_case_fpr"] == 0.0
