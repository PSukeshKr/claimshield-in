"""FastAPI service for ClaimShield — IRDAI & TPA pre-submission bill auditor."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse

from claimshield import __version__
from claimshield.auditor import audit_claim
from claimshield.config import Settings
from claimshield.db import Database
from claimshield.fhir_export import build_fhir_claim_bundle
from claimshield.irdai_rules import PPN_PACKAGES
from claimshield.logging_utils import configure_logging, request_id_var, tokenize_pii
from claimshield.models import (
    CaseCreate,
    CaseResponse,
    ClaimAuditRequest,
    ClaimAuditResponse,
    ConsentGrant,
    ConsentPurpose,
    ConsentRecord,
)

_WEB_INDEX = Path(__file__).resolve().parent.parent.parent / "web" / "index.html"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create a configured ClaimShield FastAPI application."""
    cfg = settings or Settings()
    logger = configure_logging(cfg.log_level, cfg.pii_hmac_key)
    db = Database(cfg.db_path)

    app = FastAPI(
        title="ClaimShield API",
        version=__version__,
        description=(
            "Pre-submission TPA deduction, IRDAI compliance, and room-rent proportionate-deduction "
            "auditor with NHCX/FHIR-R4 prototype export for Tier-2/3 Indian hospitals."
        ),
    )
    app.state.settings = cfg
    app.state.db = db

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def req_id_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        tok = request_id_var.set(req_id)
        try:
            resp = await call_next(request)
            resp.headers["X-Request-ID"] = req_id
            logger.info(
                "http_request",
                extra={
                    "fields": {"method": request.method, "path": request.url.path, "st": resp.status_code}
                },
            )
            return resp
        finally:
            request_id_var.reset(tok)

    def _require_case(case_id: str) -> dict[str, Any]:
        row = db.get_case(case_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case '{case_id}' not found")
        return row

    def _require_consent(case_id: str, purpose: ConsentPurpose) -> None:
        if not db.has_consent(case_id=case_id, purpose=purpose):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Active DPDP consent required for '{purpose.value}'",
            )

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        if _WEB_INDEX.exists():
            return HTMLResponse(_WEB_INDEX.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>ClaimShield API</h1><p>Visit <a href='/docs'>/docs</a>.</p>")

    @app.get("/health")
    def health() -> dict[str, Any]:
        ok = db.ping()
        return {"status": "ok" if ok else "degraded", "version": __version__, "env": cfg.env, "db_ok": ok}

    @app.get("/tariffs")
    def list_tariffs() -> list[dict[str, Any]]:
        return [
            {
                "code": r.code,
                "display_name": r.display_name,
                "ceiling_inr": r.ceiling_inr,
                "bundled_categories": sorted(c.value for c in r.bundled_categories),
            }
            for r in PPN_PACKAGES.values()
        ]

    @app.post("/audits/preview", response_model=ClaimAuditResponse)
    def preview_audit(payload: ClaimAuditRequest) -> ClaimAuditResponse:
        """Stateless sandbox preview (zero PII stored; ideal for synthetic billing checks)."""
        return audit_claim("preview", payload, tariff_tolerance_pct=cfg.tariff_tolerance_pct)

    @app.post("/cases", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
    def create_case(payload: CaseCreate) -> CaseResponse:
        case_id = f"cs_{uuid.uuid4().hex[:12]}"
        p_hash = tokenize_pii(payload.patient_ref, cfg.pii_hmac_key)
        a_hash = tokenize_pii(payload.abha_ref, cfg.pii_hmac_key) if payload.abha_ref else None
        row = db.create_case(
            case_id=case_id,
            hospital_name=payload.hospital_name,
            patient_ref_hash=p_hash,
            abha_ref_hash=a_hash,
        )
        logger.info(
            "case_created", extra={"fields": {"case_id": case_id, "patient_ref": payload.patient_ref}}
        )
        return CaseResponse(
            case_id=row["case_id"],
            hospital_name=row["hospital_name"],
            patient_ref_hash=row["patient_ref_hash"],
            abha_ref_hash=row["abha_ref_hash"],
            created_at=row["created_at"],
        )

    @app.post("/cases/{case_id}/consents", response_model=ConsentRecord, status_code=status.HTTP_201_CREATED)
    def grant_consent(case_id: str, payload: ConsentGrant) -> ConsentRecord:
        _require_case(case_id)
        return db.grant_consent(
            case_id=case_id,
            purpose=payload.purpose,
            notice_version=payload.notice_version,
            granted_by=payload.granted_by,
        )

    @app.post("/cases/{case_id}/consents/{purpose}/withdraw", response_model=ConsentRecord)
    def withdraw_consent(case_id: str, purpose: ConsentPurpose) -> ConsentRecord:
        _require_case(case_id)
        rec = db.withdraw_consent(case_id=case_id, purpose=purpose)
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=f"No consent record for '{purpose.value}'"
            )
        return rec

    @app.post("/cases/{case_id}/audit", response_model=ClaimAuditResponse)
    def run_audit(case_id: str, payload: ClaimAuditRequest) -> ClaimAuditResponse:
        _require_case(case_id)
        _require_consent(case_id, ConsentPurpose.CLAIM_AUDIT)
        res = audit_claim(case_id, payload, tariff_tolerance_pct=cfg.tariff_tolerance_pct)
        db.save_audit(
            case_id=case_id,
            request_payload=payload.model_dump(mode="json"),
            response_payload=res.model_dump(mode="json"),
        )
        return res

    @app.get("/cases/{case_id}/rebuttal", response_class=PlainTextResponse)
    def get_rebuttal(case_id: str) -> PlainTextResponse:
        _require_case(case_id)
        _require_consent(case_id, ConsentPurpose.CLAIM_AUDIT)
        stored = db.get_audit(case_id)
        if stored is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No audit saved for case")
        return PlainTextResponse(stored[1]["rebuttal_markdown"], media_type="text/markdown")

    @app.get("/cases/{case_id}/fhir")
    def get_fhir_bundle(case_id: str) -> dict[str, Any]:
        case = _require_case(case_id)
        _require_consent(case_id, ConsentPurpose.FHIR_EXPORT)
        stored = db.get_audit(case_id)
        if stored is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No audit saved for case")
        req = ClaimAuditRequest.model_validate(stored[0])
        res = ClaimAuditResponse.model_validate(stored[1])
        return build_fhir_claim_bundle(
            case_id=case_id,
            patient_ref_hash=case["patient_ref_hash"],
            req=req,
            audit=res,
        )

    return app


app = create_app()
