# Contributing

1. `pip install -e ".[dev]"`
2. Run all CI gates before submitting:
   - `ruff check src tests eval`
   - `ruff format --check src tests eval`
   - `mypy src`
   - `pytest` (coverage >= 90%)
   - `python eval/run_eval.py`
3. Use conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `ci:`).
4. Synthetic fixtures only — never commit real patient bills, ABHA IDs, or `.env`.
