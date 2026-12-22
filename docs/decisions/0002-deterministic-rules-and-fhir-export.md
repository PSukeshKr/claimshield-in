# ADR 0002 — Deterministic Rule Engine Over LLM Arithmetic + Prototype FHIR-R4 Export

- **Status:** Accepted (2026-12-22)
- **Context:** Hospital claim deductions depend on exact INR ratios (room-rent proportionate cuts, MRP implant carve-outs, PPN ceilings) where LLM hallucination causes financial liability. Meanwhile, ABDM's NHCX rail standardizes claims on FHIR-R4.
- **Decision:** Keep all financial calculations, non-payable classifications, and exemption rules 100% deterministic Python (tested + benchmarked on 100 seeded synthetic cases); export an ABDM/NHCX-aligned FHIR-R4 `Bundle` (clearly labeled prototype). Restrict future LLMs strictly to OCR/extraction into validated Pydantic schemas.
- **Trade-off:** Keyword matching misses unseen free-text phrasings (requiring periodic dictionary/PPN updates), but achieves predictable precision, zero token cost per bill, and auditable clause citations.
