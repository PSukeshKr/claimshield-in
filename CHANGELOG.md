# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [0.1.0] - 2026-12-22
### Added
- Deterministic pre-submission Indian hospital claim auditor (`src/claimshield/auditor.py`): IRDAI List-I non-payables, duplicate charges, unbundled PPN package items, PPN tariff ceilings, room-rent proportionate deductions with fixed-MRP implant carve-outs, missing implant invoice checks, SLA packet checks, and Markdown rebuttal generation.
- NHCX/ABDM-aligned FHIR-R4 `Bundle` prototype exporter (`src/claimshield/fhir_export.py`).
- DPDP Rules 2025 consent-gated FastAPI + SQLite WAL service with HMAC PII log scrubbing, `/health`, and offline-capable interactive web UI (`web/index.html`).
- Seeded 100-case synthetic evaluation harness (`eval/run_eval.py` -> `eval/results.json`) measuring rule-level precision, recall, F1, false-positive rate, and INR deduction MAE.
- Unit/integration tests (>= 90% coverage), strict `mypy`, `ruff`, pinned multi-stage Docker build, GitHub Actions CI, Dependabot, pre-commit hooks, and ADRs.
