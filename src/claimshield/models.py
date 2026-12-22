"""Pydantic v2 contracts for ClaimShield auditing, consent, and FHIR export."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class LineCategory(StrEnum):
    ROOM = "room"
    ICU = "icu"
    SURGEON = "surgeon"
    ANESTHESIA = "anesthesia"
    OT = "ot"
    NURSING = "nursing"
    DIAGNOSTICS = "diagnostics"
    PHARMACY = "pharmacy"
    CONSUMABLE = "consumable"
    IMPLANT = "implant"
    PACKAGE = "package"
    ADMIN = "admin"


class ConsentPurpose(StrEnum):
    CLAIM_AUDIT = "claim_audit"
    FHIR_EXPORT = "fhir_export"


class PolicyTerms(BaseModel):
    insurer_name: str = Field(..., min_length=2, max_length=100)
    tpa_name: str = Field(default="In-House TPA", min_length=2, max_length=100)
    sum_insured_inr: float = Field(..., gt=10_000.0, le=50_000_000.0)
    room_rent_cap_per_day_inr: float | None = Field(default=None, gt=0.0, le=200_000.0)
    consumables_rider_active: bool = False
    copay_pct: float = Field(default=0.0, ge=0.0, le=50.0)


class ClaimLineItem(BaseModel):
    line_id: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=2, max_length=180)
    category: LineCategory
    amount_inr: float = Field(..., gt=0.0, le=20_000_000.0)
    service_date: str = Field(default="2026-12-20", pattern=r"^\d{4}-\d{2}-\d{2}$")
    is_mrp_implant: bool = False
    has_implant_invoice: bool = True
    is_bundled_component: bool = False
    tpa_flagged_prop_deduction: bool = False


class DocumentChecklist(BaseModel):
    pre_auth_id_present: bool = True
    discharge_summary_present: bool = True
    itemized_bill_present: bool = True
    implant_invoices_attached: bool = True
    diagnostic_reports_attached: bool = True


class ClaimAuditRequest(BaseModel):
    hospital_name: str = Field(..., min_length=2, max_length=120)
    procedure_package_code: str | None = Field(default=None, max_length=40)
    actual_room_rate_per_day_inr: float = Field(..., gt=0.0, le=200_000.0)
    policy: PolicyTerms
    documents: DocumentChecklist = Field(default_factory=DocumentChecklist)
    line_items: list[ClaimLineItem] = Field(..., min_length=1, max_length=300)
    use_type: Literal["preauthorization", "claim"] = "claim"


class AuditFinding(BaseModel):
    rule_code: str
    severity: Literal["high", "medium", "low"]
    line_id: str | None
    predicted_deduction_inr: float
    recoverable_inr: float
    clause_ref: str
    message: str
    recommended_action: str


class ClaimAuditResponse(BaseModel):
    case_id: str
    hospital_name: str
    claimed_total_inr: float
    room_rent_prop_ratio: float
    predicted_tpa_deduction_inr: float
    recoverable_via_action_inr: float
    legally_exempt_implant_inr: float
    expected_copay_inr: float
    net_expected_payout_inr: float
    readiness_score: int = Field(..., ge=0, le=100)
    risk_band: Literal["green", "amber", "red"]
    findings: list[AuditFinding]
    rebuttal_markdown: str


class CaseCreate(BaseModel):
    hospital_name: str = Field(..., min_length=2, max_length=120)
    patient_ref: str = Field(..., min_length=3, max_length=80)
    abha_ref: str | None = Field(default=None, max_length=40)


class CaseResponse(BaseModel):
    case_id: str
    hospital_name: str
    patient_ref_hash: str
    abha_ref_hash: str | None
    created_at: str


class ConsentGrant(BaseModel):
    purpose: ConsentPurpose
    notice_version: str = Field(default="dpdp-2025-v1", min_length=3, max_length=32)
    granted_by: str = Field(..., min_length=2, max_length=80)


class ConsentRecord(BaseModel):
    case_id: str
    purpose: ConsentPurpose
    notice_version: str
    status: Literal["active", "withdrawn"]
    granted_at: str
    withdrawn_at: str | None = None
