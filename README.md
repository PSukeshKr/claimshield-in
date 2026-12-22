# ClaimShield (`claimshield-in`)

![CI](https://github.com/PSukeshKr/claimshield-in/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-22c55e)

**Pre-submission TPA deduction, IRDAI compliance, and room-rent proportionate-deduction auditor with NHCX/FHIR-R4 prototype export for Tier-2/3 Indian hospitals.**

Small single-location Indian nursing homes (20–100 beds) routinely lose `5–15%` of cashless claim payouts to silent TPA deductions (List-I non-payables, duplicate lines, unbundled PPN package items, missing implant invoices, and room-rent proportionate cuts). Enterprise chains buy `AuditorX`/`Vitraya`; small hospitals run on Excel and one billing clerk. ClaimShield catches deduction risks *before* submission — deterministically, in `<0.1 ms` per bill — while generating a clause-cited rebuttal memo and an ABDM/NHCX-aligned FHIR-R4 `Bundle`.

---

## Architecture

```mermaid
flowchart LR
    CLERK["Nursing-Home Billing Clerk / UI"] --> API["ClaimShield FastAPI + Request-ID"]
    API --> CONS["DPDP Rules 2025 Consent Gate"]
    API --> AUD["Deterministic IRDAI / PPN Rule Engine"]
    AUD --> REB["Clause-Cited Markdown Rebuttal"]
    AUD --> FHIR["FHIR-R4 Claim Bundle Exporter (Prototype)"]
    CONS --> DB[("SQLite WAL (HMAC PII Hashes)")]
    API --> LOG["JSON Logs (PII Scrubbed)"]
```

---

## What It Catches (7 Deterministic Rules)

| Rule | What It Protects |
|---|---|
| `DUPLICATE_CHARGE` | Identical line item + amount + service date (multi-day room charges on distinct dates are **not** flagged) |
| `IRDAI_NON_PAYABLE_LIST_I` | Toiletries, registration/file charges, attendant meals, PPE/gowns (waived automatically if consumables rider active) |
| `PPN_TARIFF_MISMATCH` | Package totals exceeding contracted PPN/GIPSA ceiling beyond configurable tolerance (`2%`) |
| `UNBUNDLED_PACKAGE_ITEM` | Surgeon/anesthesia/OT/nursing billed separately under an active bundled package |
| `ROOM_RENT_PROPORTIONATE_DEDUCTION` & `ROOM_RENT_CAP_EXCESS` | Exact `cap / actual` ratio applied strictly to associate expenses — **exempts pharmacy, consumables, ICU, and fixed-MRP implants** |
| `IMPLANT_MRP_DEDUCTION_ILLEGAL` & `MISSING_IMPLANT_INVOICE` | Flags wrongful proportionate cuts on fixed-MRP implants and missing GST/barcode invoices |
| `SLA_RISK_INCOMPLETE_DOCS` | Flags missing pre-auth/discharge summary/itemized bill threatening IRDAI's **1-hr pre-auth / 3-hr discharge** clocks |

---

## Reproducible Evaluation Benchmark ([eval/results.json](eval/results.json))

**Specs:** Python `3.12.10` · Windows 11 (`AMD64`) · Seed `2026` · `100` synthetic Tier-2/3 hospital claims (injected errors + multi-day hard negatives + **paraphrased non-payable hard positives**).

| Metric | Measured Value |
|---|---:|
| Rule Precision | **`1.0000`** (`TP=206, FP=0`) |
| Rule Recall | **`0.9450`** (`FN=12` paraphrased non-payables) |
| Rule F1 | **`0.9717`** |
| Clean-Case False-Positive Rate | **`0.0000`** (`11` clean claims) |
| Deduction MAE (INR) | **`₹104.00`** |
| Mean Audit Latency | **`0.090 ms`** / claim |

---

## 3-Command Local Run

```bash
python -m venv .venv && .venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python eval\run_eval.py
.venv\Scripts\uvicorn claimshield.api:app --reload
```

Open `http://127.0.0.1:8000` for the interactive sandbox UI, or `http://127.0.0.1:8000/docs` for OpenAPI.

---

## Limitations & Failure Analysis

1. **Keyword recall ceiling (`FN=12`, `R=0.9450`):** Paraphrased non-payables like *"Comfort hygiene pack"* or *"Desk intake levy"* bypass exact keyword rules (`eval_6`, `eval_15`, `eval_18`, `eval_24`, `eval_26` in `eval/results.json`). Next step: add an LLM/embedding extraction stage *upstream* of deterministic arithmetic, gated by Pydantic schema + human confirmation.
2. **Reference tariffs only:** `src/claimshield/irdai_rules.py` contains an illustrative subset of IRDAI List-I keywords and PPN ceilings; production deployments must load each hospital's signed insurer rate sheets.
3. **Prototype FHIR-R4 export:** Emits ABDM/NHCX-inspired FHIR-R4 `Bundle` JSON (`prototype-not-nhcx-certified`); not yet validated against the official NHCX sandbox or validator.
4. **No OCR/PDF parser or auth yet:** Accepts structured JSON; Phase 2 adds PDF/Excel intake, OIDC/RBAC, Postgres RLS, and KMS key management. Not formal legal or regulatory advice.

### Postmortem
- **What broke:** Initial pytest integration tests failed on 2 assertions: `hospital_name="H"` tripped Pydantic's `min_length=2` validation (`422`), and the determinism test asserted exact equality on `mean_latency_ms` (`0.083 ms` vs `0.073 ms`).
- **How measured:** `python -m pytest` captured the exact `422` JSON log line and dict diff (`Omitting 9 identical items`).
- **Trade-off chosen:** Updated the synthetic test input to `"Demo Clinic"` and excluded wall-clock latency from the determinism assertion while keeping every accuracy metric strictly compared.

---

## Design Records & Hygiene
- [ADR 0001 — Tier-2/3 Hospital Wedge](docs/decisions/0001-tier2-hospital-audit-wedge.md) *(why this beat medical tourism & eldercare)*
- [ADR 0002 — Deterministic Rules & FHIR-R4 Export](docs/decisions/0002-deterministic-rules-and-fhir-export.md)
- [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · [LICENSE](LICENSE)
