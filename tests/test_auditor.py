"""Unit tests for ClaimShield IRDAI rules, proportionate deductions, and rebuttal output."""

from __future__ import annotations

from claimshield.auditor import audit_claim
from claimshield.models import (
    ClaimAuditRequest,
    ClaimLineItem,
    DocumentChecklist,
    LineCategory,
    PolicyTerms,
)


def test_clean_claim_scores_100_green() -> None:
    req = ClaimAuditRequest(
        hospital_name="Clean Care Clinic",
        procedure_package_code="PPN-LAP-CHOL",
        actual_room_rate_per_day_inr=4500.0,
        policy=PolicyTerms(
            insurer_name="Acme Health", sum_insured_inr=400_000.0, room_rent_cap_per_day_inr=5000.0
        ),
        line_items=[
            ClaimLineItem(
                line_id="L1",
                description="Laparoscopic Cholecystectomy",
                category=LineCategory.PACKAGE,
                amount_inr=62_000.0,
                service_date="2026-12-18",
            ),
            ClaimLineItem(
                line_id="L2",
                description="Private Room Rent",
                category=LineCategory.ROOM,
                amount_inr=4500.0,
                service_date="2026-12-18",
            ),
            ClaimLineItem(
                line_id="L3",
                description="Private Room Rent",
                category=LineCategory.ROOM,
                amount_inr=4500.0,
                service_date="2026-12-19",
            ),
        ],
    )
    res = audit_claim("cs_clean", req)
    assert res.readiness_score == 100
    assert res.risk_band == "green"
    assert res.predicted_tpa_deduction_inr == 0.0
    assert res.findings == []
    assert "No deduction risks detected" in res.rebuttal_markdown


def test_room_rent_prop_deduction_exempts_mrp_implant_and_catches_violations() -> None:
    req = ClaimAuditRequest(
        hospital_name="Tier-2 Ortho",
        procedure_package_code="PPN-TKR-UNI",
        actual_room_rate_per_day_inr=8000.0,
        policy=PolicyTerms(
            insurer_name="Star Demo",
            sum_insured_inr=500_000.0,
            room_rent_cap_per_day_inr=4000.0,  # 50% ratio
            copay_pct=10.0,
        ),
        documents=DocumentChecklist(discharge_summary_present=False, implant_invoices_attached=False),
        line_items=[
            ClaimLineItem(
                line_id="L1", description="TKR Package", category=LineCategory.PACKAGE, amount_inr=220_000.0
            ),
            ClaimLineItem(
                line_id="L2", description="Deluxe Room", category=LineCategory.ROOM, amount_inr=8000.0
            ),
            ClaimLineItem(
                line_id="L3", description="Toiletries Kit", category=LineCategory.ADMIN, amount_inr=1000.0
            ),
            ClaimLineItem(
                line_id="L4",
                description="Surgeon Assistant",
                category=LineCategory.SURGEON,
                amount_inr=10_000.0,
                is_bundled_component=True,
            ),
            ClaimLineItem(
                line_id="L5",
                description="CBC Panel",
                category=LineCategory.DIAGNOSTICS,
                amount_inr=2000.0,
                service_date="2026-12-19",
            ),
            ClaimLineItem(
                line_id="L6",
                description="CBC Panel",
                category=LineCategory.DIAGNOSTICS,
                amount_inr=2000.0,
                service_date="2026-12-19",
            ),
            ClaimLineItem(
                line_id="L7",
                description="Knee Implant MRP",
                category=LineCategory.IMPLANT,
                amount_inr=70_000.0,
                is_mrp_implant=True,
                has_implant_invoice=False,
                tpa_flagged_prop_deduction=True,
            ),
        ],
    )
    res = audit_claim("cs_full", req)
    codes = {f.rule_code for f in res.findings}
    assert res.room_rent_prop_ratio == 0.5
    assert res.legally_exempt_implant_inr == 70_000.0
    assert {
        "PPN_TARIFF_MISMATCH",
        "ROOM_RENT_CAP_EXCESS",
        "IRDAI_NON_PAYABLE_LIST_I",
        "UNBUNDLED_PACKAGE_ITEM",
        "DUPLICATE_CHARGE",
        "ROOM_RENT_PROPORTIONATE_DEDUCTION",
        "IMPLANT_MRP_DEDUCTION_ILLEGAL",
        "MISSING_IMPLANT_INVOICE",
        "SLA_RISK_INCOMPLETE_DOCS",
    }.issubset(codes)
    assert res.recoverable_via_action_inr == 2000.0 + 35_000.0 + 70_000.0
    assert res.expected_copay_inr > 0.0
    assert res.net_expected_payout_inr < res.claimed_total_inr


def test_consumables_rider_waives_eligible_non_payable() -> None:
    req = ClaimAuditRequest(
        hospital_name="Care Plus",
        actual_room_rate_per_day_inr=4000.0,
        policy=PolicyTerms(
            insurer_name="Rider Health",
            sum_insured_inr=300_000.0,
            consumables_rider_active=True,
        ),
        line_items=[
            ClaimLineItem(
                line_id="L1", description="PPE Kit", category=LineCategory.CONSUMABLE, amount_inr=1200.0
            ),
            ClaimLineItem(
                line_id="L2", description="Registration Fee", category=LineCategory.ADMIN, amount_inr=800.0
            ),
        ],
    )
    res = audit_claim("cs_rider", req)
    flagged_ids = [f.line_id for f in res.findings]
    assert "L1" not in flagged_ids
    assert "L2" in flagged_ids
