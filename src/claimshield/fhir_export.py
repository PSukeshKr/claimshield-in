"""NHCX/ABDM-aligned FHIR-R4 Claim Bundle exporter (prototype schema).

Note: Emits clean FHIR-R4 JSON structures modeled on ABDM NHCX concepts; NOT
officially NHCX-certified. No raw PII is included — patient_ref is HMAC-tokenized.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from claimshield.models import ClaimAuditRequest, ClaimAuditResponse


def build_fhir_claim_bundle(
    *,
    case_id: str,
    patient_ref_hash: str,
    req: ClaimAuditRequest,
    audit: ClaimAuditResponse,
) -> dict[str, Any]:
    """Serialize an audited claim into a FHIR-R4 collection Bundle."""
    now = datetime.now(UTC).isoformat()
    patient_id = f"pat-{patient_ref_hash}"
    coverage_id = f"cov-{case_id}"
    claim_id = f"clm-{case_id}"

    items = [
        {
            "sequence": idx,
            "productOrService": {
                "coding": [
                    {
                        "system": "https://claimshield.local/codes/line-category",
                        "code": line.category.value,
                        "display": line.category.value.replace("_", " ").title(),
                    }
                ],
                "text": line.description,
            },
            "servicedDate": line.service_date,
            "unitPrice": {"value": round(line.amount_inr, 2), "currency": "INR"},
            "net": {"value": round(line.amount_inr, 2), "currency": "INR"},
        }
        for idx, line in enumerate(req.line_items, start=1)
    ]

    return {
        "resourceType": "Bundle",
        "id": f"bundle-{case_id}",
        "type": "collection",
        "timestamp": now,
        "meta": {
            "profile": ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/ClaimBundle"],
            "tag": [{"code": "prototype-not-nhcx-certified"}],
        },
        "entry": [
            {
                "fullUrl": f"urn:uuid:{patient_id}",
                "resource": {
                    "resourceType": "Patient",
                    "id": patient_id,
                    "identifier": [
                        {"system": "https://claimshield.local/hmac-patient", "value": patient_ref_hash}
                    ],
                },
            },
            {
                "fullUrl": f"urn:uuid:{coverage_id}",
                "resource": {
                    "resourceType": "Coverage",
                    "id": coverage_id,
                    "status": "active",
                    "beneficiary": {"reference": f"Patient/{patient_id}"},
                    "payor": [{"display": req.policy.insurer_name}],
                    "costToBeneficiary": [
                        {
                            "valueMoney": {
                                "value": audit.expected_copay_inr,
                                "currency": "INR",
                            }
                        }
                    ],
                },
            },
            {
                "fullUrl": f"urn:uuid:{claim_id}",
                "resource": {
                    "resourceType": "Claim",
                    "id": claim_id,
                    "status": "active",
                    "type": {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/claim-type",
                                "code": "institutional",
                            }
                        ]
                    },
                    "use": req.use_type,
                    "patient": {"reference": f"Patient/{patient_id}"},
                    "created": now,
                    "provider": {"display": req.hospital_name},
                    "insurer": {"display": req.policy.insurer_name},
                    "priority": {"coding": [{"code": "normal"}]},
                    "insurance": [
                        {"sequence": 1, "focal": True, "coverage": {"reference": f"Coverage/{coverage_id}"}}
                    ],
                    "item": items,
                    "total": {"value": audit.claimed_total_inr, "currency": "INR"},
                    "extension": [
                        {
                            "url": "https://claimshield.local/ext/readiness-score",
                            "valueInteger": audit.readiness_score,
                        },
                        {
                            "url": "https://claimshield.local/ext/predicted-deduction-inr",
                            "valueMoney": {"value": audit.predicted_tpa_deduction_inr, "currency": "INR"},
                        },
                    ],
                },
            },
        ],
    }
