# SPEC: AI Intake Ops

## Objetivo
Motor de ingesta y triage operativo para PyMEs argentinas que transforma mensajes no estructurados (webhooks, email, WhatsApp, CSV) en tickets tipados, priorizados y listos para accionar.

## Contratos principales
- `POST /api/intake`: recibe un `IntakeRequest`, garantiza idempotencia vía `idempotency_key`, ejecuta extracción estructurada (`ExtractionResult`) y persiste `Ticket` + `WebhookEvent`.
- `POST /api/intake/csv`: ingesta batch desde CSV con columna obligatoria `message`.
- `GET /api/tickets`: listado filtrable por `categoria`, `prioridad`, `estado` y texto libre `q`.
- `PATCH /api/tickets/{id}`: actualiza estado operativo (`NUEVO | EN_PROCESO | RESUELTO`).
- `GET /api/tickets/export`: exportación CSV lista para planillas/BI.
- `POST /api/evals/run` y `GET /api/evals/latest`: evaluación determinista sobre `data/eval_cases.json` (15 casos etiquetados).

## Esquema de extracción
- `categoria`: `FACTURACION | SOPORTE_IT | TURNOS | RECLAMO | CONSULTA`
- `prioridad`: `ALTA | MEDIA | BAJA`
- `sentimiento`: `NEGATIVO | NEUTRO | POSITIVO`
- `cliente_detectado`, `cuit_o_email`, `monto_ars`, `resumen`, `accion_sugerida`, `confianza`, `provider`
