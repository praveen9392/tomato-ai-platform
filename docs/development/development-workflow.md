# Development Workflow

1. Create a feature branch from `main`.
2. Implement changes in `backend/` or `frontend/` following `clean-production-python`.
3. Update relevant `docs/` files for any architecture, API, or config changes.
4. Run `ruff check app tests`, `black --check app tests`, and `pytest -v` in `backend/.venv`.
5. Commit using conventional commits (`feat(scope): summary`) and let pre-commit hooks validate.
