"""Aplicación FastAPI para AI Intake Ops."""

from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ai_intake.config import get_settings
from ai_intake.db import get_db, init_db
from ai_intake.evals import run_eval_suite
from ai_intake.extractor import extract_intake
from ai_intake.models import EvalRun, Ticket, WebhookEvent
from ai_intake.schemas import (
    CsvImportResponse,
    EvalCaseResult,
    EvalRunOut,
    ExtractionResult,
    IntakeRequest,
    IntakeResponse,
    TicketOut,
    TicketStats,
    TicketStatusUpdate,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AI Intake Ops",
    version="1.0.0",
    description="Motor de ingesta, triage y extracción estructurada para PyMEs argentinas.",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _process_intake(db: Session, payload: IntakeRequest) -> IntakeResponse:
    """Procesa un intake garantizando idempotencia por idempotency_key."""
    if payload.idempotency_key:
        existing = db.scalar(
            select(Ticket).where(Ticket.idempotency_key == payload.idempotency_key)
        )
        if existing:
            db.add(
                WebhookEvent(
                    ticket_id=existing.id,
                    idempotency_key=payload.idempotency_key,
                    source=payload.source,
                    deduplicated=1,
                    payload_json=payload.model_dump_json(),
                )
            )
            db.commit()
            extraction = ExtractionResult(
                categoria=existing.categoria,  # type: ignore[arg-type]
                prioridad=existing.prioridad,  # type: ignore[arg-type]
                sentimiento=existing.sentimiento,  # type: ignore[arg-type]
                cliente_detectado=existing.cliente_detectado,
                cuit_o_email=existing.cuit_o_email,
                monto_ars=existing.monto_ars,
                resumen=existing.resumen,
                accion_sugerida=existing.accion_sugerida,
                confianza=existing.confianza,
                provider=existing.provider,
            )
            return IntakeResponse(
                deduplicated=True,
                ticket=TicketOut.model_validate(existing),
                extraction=extraction,
            )

    extraction = extract_intake(
        payload.message,
        sender_name=payload.sender_name,
        sender_contact=payload.sender_contact,
        subject=payload.subject,
    )
    ticket = Ticket(
        idempotency_key=payload.idempotency_key,
        source=payload.source,
        sender_name=payload.sender_name,
        sender_contact=payload.sender_contact,
        subject=payload.subject,
        raw_message=payload.message,
        categoria=extraction.categoria,
        prioridad=extraction.prioridad,
        sentimiento=extraction.sentimiento,
        estado="NUEVO",
        cliente_detectado=extraction.cliente_detectado,
        cuit_o_email=extraction.cuit_o_email,
        monto_ars=extraction.monto_ars,
        resumen=extraction.resumen,
        accion_sugerida=extraction.accion_sugerida,
        confianza=extraction.confianza,
        provider=extraction.provider,
    )
    db.add(ticket)
    db.flush()
    db.add(
        WebhookEvent(
            ticket_id=ticket.id,
            idempotency_key=payload.idempotency_key,
            source=payload.source,
            deduplicated=0,
            payload_json=payload.model_dump_json(),
        )
    )
    db.commit()
    db.refresh(ticket)
    return IntakeResponse(
        deduplicated=False,
        ticket=TicketOut.model_validate(ticket),
        extraction=extraction,
    )


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "service": "ai-intake-ops", "provider": settings.ai_provider}


@app.post("/api/intake", response_model=IntakeResponse, status_code=201)
def create_intake(
    payload: IntakeRequest,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> IntakeResponse:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(status_code=401, detail="Webhook secret inválido.")
    return _process_intake(db, payload)


@app.post("/api/intake/csv", response_model=CsvImportResponse)
async def import_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> CsvImportResponse:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Se requiere un archivo .csv válido.")
    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "message" not in {f.strip().lower() for f in reader.fieldnames}:
        raise HTTPException(status_code=400, detail="El CSV debe incluir la columna 'message'.")

    processed = 0
    created = 0
    deduplicated = 0
    tickets: list[TicketOut] = []

    for row in reader:
        norm = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
        message = norm.get("message", "")
        if len(message) < 5:
            continue
        req = IntakeRequest(
            source="csv",
            sender_name=norm.get("sender_name") or None,
            sender_contact=norm.get("sender_contact") or None,
            subject=norm.get("subject") or None,
            message=message,
            idempotency_key=norm.get("idempotency_key") or None,
        )
        res = _process_intake(db, req)
        processed += 1
        if res.deduplicated:
            deduplicated += 1
        else:
            created += 1
        tickets.append(res.ticket)

    return CsvImportResponse(
        processed=processed,
        created=created,
        deduplicated=deduplicated,
        tickets=tickets,
    )


@app.get("/api/tickets", response_model=list[TicketOut])
def list_tickets(
    categoria: str | None = Query(default=None),
    prioridad: str | None = Query(default=None),
    estado: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[TicketOut]:
    stmt = select(Ticket).order_by(desc(Ticket.created_at), desc(Ticket.id)).limit(limit)
    if categoria:
        stmt = stmt.where(Ticket.categoria == categoria.upper())
    if prioridad:
        stmt = stmt.where(Ticket.prioridad == prioridad.upper())
    if estado:
        stmt = stmt.where(Ticket.estado == estado.upper())
    rows = db.scalars(stmt).all()
    if q:
        needle = q.lower()
        rows = [
            t
            for t in rows
            if needle in t.cliente_detectado.lower()
            or needle in t.resumen.lower()
            or needle in t.raw_message.lower()
        ]
    return [TicketOut.model_validate(t) for t in rows]


@app.get("/api/tickets/export")
def export_tickets_csv(
    categoria: str | None = Query(default=None),
    prioridad: str | None = Query(default=None),
    estado: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    stmt = select(Ticket).order_by(desc(Ticket.id))
    if categoria:
        stmt = stmt.where(Ticket.categoria == categoria.upper())
    if prioridad:
        stmt = stmt.where(Ticket.prioridad == prioridad.upper())
    if estado:
        stmt = stmt.where(Ticket.estado == estado.upper())
    rows = db.scalars(stmt).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "fecha",
            "origen",
            "cliente",
            "cuit_o_email",
            "categoria",
            "prioridad",
            "sentimiento",
            "estado",
            "monto_ars",
            "confianza",
            "resumen",
            "accion_sugerida",
        ]
    )
    for t in rows:
        writer.writerow(
            [
                t.id,
                t.created_at.isoformat(),
                t.source,
                t.cliente_detectado,
                t.cuit_o_email or "",
                t.categoria,
                t.prioridad,
                t.sentimiento,
                t.estado,
                f"{t.monto_ars:.2f}" if t.monto_ars is not None else "",
                f"{t.confianza:.2f}",
                t.resumen,
                t.accion_sugerida,
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ai-intake-tickets.csv"'},
    )


@app.get("/api/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)) -> TicketOut:
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket no encontrado.")
    return TicketOut.model_validate(ticket)


@app.patch("/api/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: Session = Depends(get_db),
) -> TicketOut:
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket no encontrado.")
    ticket.estado = payload.estado
    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)


@app.get("/api/stats", response_model=TicketStats)
def get_stats(db: Session = Depends(get_db)) -> TicketStats:
    rows = db.scalars(select(Ticket)).all()
    por_categoria: dict[str, int] = {}
    por_prioridad: dict[str, int] = {}
    alta = 0
    pendientes = 0
    resueltos = 0
    monto_total = 0.0

    for t in rows:
        por_categoria[t.categoria] = por_categoria.get(t.categoria, 0) + 1
        por_prioridad[t.prioridad] = por_prioridad.get(t.prioridad, 0) + 1
        if t.prioridad == "ALTA":
            alta += 1
        if t.estado == "RESUELTO":
            resueltos += 1
        else:
            pendientes += 1
        if t.monto_ars:
            monto_total += t.monto_ars

    latest_eval = db.scalar(select(EvalRun).order_by(desc(EvalRun.id)).limit(1))
    return TicketStats(
        total=len(rows),
        alta_prioridad=alta,
        pendientes=pendientes,
        resueltos=resueltos,
        monto_total_ars=round(monto_total, 2),
        por_categoria=por_categoria,
        por_prioridad=por_prioridad,
        eval_accuracy=latest_eval.overall_accuracy if latest_eval else None,
    )


@app.post("/api/evals/run", response_model=EvalRunOut)
def trigger_evals(db: Session = Depends(get_db)) -> EvalRunOut:
    result = run_eval_suite(db=db)
    return EvalRunOut(
        id=result["id"],
        provider=result["provider"],
        total_cases=result["total_cases"],
        passed_cases=result["passed_cases"],
        categoria_accuracy=result["categoria_accuracy"],
        prioridad_accuracy=result["prioridad_accuracy"],
        monto_accuracy=result["monto_accuracy"],
        overall_accuracy=result["overall_accuracy"],
        created_at=result["created_at"],
        details=[EvalCaseResult(**d) for d in result["details"]],
    )


@app.get("/api/evals/latest", response_model=EvalRunOut | None)
def get_latest_eval(db: Session = Depends(get_db)) -> EvalRunOut | None:
    record = db.scalar(select(EvalRun).order_by(desc(EvalRun.id)).limit(1))
    if not record:
        return None
    details = [EvalCaseResult(**d) for d in json.loads(record.details_json)]
    return EvalRunOut(
        id=record.id,
        provider=record.provider,
        total_cases=record.total_cases,
        passed_cases=record.passed_cases,
        categoria_accuracy=record.categoria_accuracy,
        prioridad_accuracy=record.prioridad_accuracy,
        monto_accuracy=record.monto_accuracy,
        overall_accuracy=record.overall_accuracy,
        created_at=record.created_at,
        details=details,
    )
