"""Full-pipeline integration tests for the ClaimShield FastAPI service."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient

from claimshield.api import create_app
from claimshield.config import Settings
from claimshield.logging_utils import JsonFormatter, tokenize_pii


def _client(tmp_path: Path) -> TestClient:
    return TestClient(
        create_app(
            Settings(
                env="test",
                db_path=str(tmp_path / "cs.db"),
                pii_hmac_key="test-hmac-key-0123456789abcdef",
            )
        )
    )


def test_end_to_end_consent_audit_rebuttal_fhir_and_erasure(tmp_path: Path) -> None:
    c = _client(tmp_path)

    # Home + health + tariffs
    assert c.get("/").status_code == 200
    h = c.get("/health", headers={"X-Request-ID": "req-1"})
    assert h.status_code == 200 and h.headers["X-Request-ID"] == "req-1" and h.json()["db_ok"] is True
    assert len(c.get("/tariffs").json()) >= 5

    # Stateless preview works without storing PII
    audit_payload = {
        "hospital_name": "Sunrise Nursing Home",
        "procedure_package_code": "PPN-LAP-CHOL",
        "actual_room_rate_per_day_inr": 6000.0,
        "policy": {
            "insurer_name": "Demo Insurer",
            "sum_insured_inr": 300000.0,
            "room_rent_cap_per_day_inr": 4000.0,
        },
        "line_items": [
            {"line_id": "L1", "description": "Lap Chole", "category": "package", "amount_inr": 62000.0},
            {"line_id": "L2", "description": "Toiletries", "category": "admin", "amount_inr": 800.0},
        ],
    }
    prev = c.post("/audits/preview", json=audit_payload)
    assert prev.status_code == 200 and prev.json()["predicted_tpa_deduction_inr"] == 800.0

    # Create case — identifiers HMAC-hashed
    assert c.get("/cases/cs_nope/rebuttal").status_code == 404
    created = c.post(
        "/cases",
        json={
            "hospital_name": "Sunrise Nursing Home",
            "patient_ref": "MRN-9981",
            "abha_ref": "91-1234-5678-9012",
        },
    )
    assert created.status_code == 201
    cid = created.json()["case_id"]
    assert "MRN-9981" not in created.text and "91-1234-5678-9012" not in created.text

    # 403 before consent
    assert c.post(f"/cases/{cid}/audit", json=audit_payload).status_code == 403
    assert c.get(f"/cases/{cid}/fhir").status_code == 403

    # Grant claim_audit consent -> audit + rebuttal ok; missing audit -> 404 before audit
    assert (
        c.post(
            f"/cases/{cid}/consents", json={"purpose": "claim_audit", "granted_by": "billing_clerk"}
        ).status_code
        == 201
    )
    assert c.get(f"/cases/{cid}/rebuttal").status_code == 404
    assert c.post(f"/cases/{cid}/audit", json=audit_payload).status_code == 200
    reb = c.get(f"/cases/{cid}/rebuttal")
    assert reb.status_code == 200 and "IRDAI List-I" in reb.text

    # Grant fhir_export consent -> FHIR-R4 Bundle exported
    assert (
        c.post(
            f"/cases/{cid}/consents", json={"purpose": "fhir_export", "granted_by": "billing_clerk"}
        ).status_code
        == 201
    )
    fhir = c.get(f"/cases/{cid}/fhir")
    assert fhir.status_code == 200 and fhir.json()["resourceType"] == "Bundle"

    # Withdraw all consents -> purges saved audit & PII hash
    assert c.post(f"/cases/{cid}/consents/claim_audit/withdraw").status_code == 200
    assert c.post(f"/cases/{cid}/consents/fhir_export/withdraw").status_code == 200
    assert c.post(f"/cases/{cid}/audit", json=audit_payload).status_code == 403
    assert c.post("/cases/cs_nope/consents/claim_audit/withdraw").status_code == 404
    assert c.post(f"/cases/{cid}/consents/claim_audit/withdraw").status_code == 200


def test_missing_consent_record_404_and_logger_scrubs_pii(tmp_path: Path) -> None:
    c = _client(tmp_path)
    cid = c.post("/cases", json={"hospital_name": "Demo Clinic", "patient_ref": "SECRET-1"}).json()["case_id"]
    assert c.post(f"/cases/{cid}/consents/fhir_export/withdraw").status_code == 404

    fmt = JsonFormatter("my-secret-key-123456")
    rec = logging.LogRecord("claimshield", logging.INFO, "", 1, "evt", (), None)
    rec.fields = {"patient_ref": "RAW-MRN-1", "path": "/cases"}
    data = json.loads(fmt.format(rec))
    assert data["patient_ref"] == tokenize_pii("RAW-MRN-1", "my-secret-key-123456")
    assert "RAW-MRN-1" not in json.dumps(data)
