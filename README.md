# AI Intake Ops

[![CI](https://github.com/jrv-f/ai-intake-ops/actions/workflows/ci.yml/badge.svg)](https://github.com/jrv-f/ai-intake-ops/actions/workflows/ci.yml)

Motor de ingesta, triage y extracción estructurada con IA para operaciones de PyMEs argentinas. Recibe mensajes operativos por webhook, CSV o dashboard web, extrae entidades con esquema Pydantic v2 estricto (categoría, prioridad, sentimiento, CUIT/email, monto en ARS, resumen y acción sugerida), garantiza idempotencia y evalúa la calidad sobre un dataset dorado determinista.

![AI Intake Ops Dashboard](https://raw.githubusercontent.com/jrv-f/ai-intake-ops/main/docs/screenshots/dashboard.png?v=3)

## Arquitectura

```text
Webhook / Email / WhatsApp / CSV / Dashboard
                 │
                 ▼
         FastAPI (/api/intake)
        ┌────────┴────────┐
        │   Idempotencia  │  (idempotency_key: deduplicated=true)
        └────────┬────────┘
                 ▼
     Extractor Estructurado (Pydantic v2)
     ├─ AI_PROVIDER=offline   (determinista, cero costo)
     ├─ AI_PROVIDER=openai    (adapter HTTP opcional)
     └─ AI_PROVIDER=anthropic (adapter HTTP opcional)
                 │
                 ▼
     SQLAlchemy 2 (SQLite / PostgreSQL)
     tickets, webhook_events, eval_runs
```

## Endpoints principales

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/` | Dashboard web operativo |
| `GET` | `/health` | Estado del servicio y proveedor activo |
| `POST` | `/api/intake` | Ingesta individual con idempotencia |
| `POST` | `/api/intake/csv` | Ingesta batch por archivo CSV |
| `GET` | `/api/tickets` | Listado filtrable (`categoria`, `prioridad`, `estado`, `q`) |
| `PATCH` | `/api/tickets/{id}` | Actualiza estado (`NUEVO`, `EN_PROCESO`, `RESUELTO`) |
| `GET` | `/api/tickets/export` | Exporta la bandeja a CSV |
| `GET` | `/api/stats` | KPIs agregados y última precisión de evals |
| `POST` | `/api/evals/run` | Corre los 15 casos del dataset dorado |

## Evaluaciones deterministas

El proyecto incluye `data/eval_cases.json` con 15 casos etiquetados de PyMEs argentinas (facturación en ARS, incidentes IT, turnos, reclamos y consultas). El runner valida categoría, prioridad y extracción exacta de montos en ARS (`$845.000,50`, `ARS 320.000`, etc.).

## Inicio rápido (Local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest ruff

export PYTHONPATH=src
python -m ai_intake.seed
uvicorn ai_intake.main:app --reload
```

Abrí `http://127.0.0.1:8000` para ver el dashboard o `http://127.0.0.1:8000/docs` para Swagger UI.

## Docker

```bash
docker compose up --build
```

## Calidad y CI

```bash
ruff check src tests
PYTHONPATH=src pytest -v
```
