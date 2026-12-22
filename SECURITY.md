# Security Policy

- Do **not** open public issues for vulnerabilities or patient-data exposure risks.
- **Zero PHI in logs:** `patient_ref` and `abha_ref` are HMAC-SHA256 tokenized prior to JSON log emission.
- **DPDP Rules 2025 design:** Consent-gated processing (`403` without active purpose consent); withdrawal purges stored identifiers and saved audit payloads once zero active consents remain.
- **No real hospital bills or patient PDFs:** This repository contains synthetic test fixtures only.
- **Production gap disclaimer:** Single-node SQLite MVP; production multi-tenant deployment requires OIDC/RBAC, Postgres RLS, KMS envelope encryption, TLS termination, and signed insurer PPN contracts.
