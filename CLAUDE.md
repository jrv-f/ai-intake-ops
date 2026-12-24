# CLAUDE.md — Guía rápida del repositorio

- Código fuente en `src/ai_intake/` (`PYTHONPATH=src`).
- Proveedor por defecto: `AI_PROVIDER=offline` (determinista, sin costo ni red).
- Base de datos por defecto: `sqlite:///./data/intake.db` (compatible con PostgreSQL via `DATABASE_URL`).
- Comandos clave:
  - `ruff check src tests`
  - `pytest -v`
  - `python -m ai_intake.seed`
  - `uvicorn ai_intake.main:app --reload`
- No commitear `data/*.db`, `.env` ni `.venv/`.
