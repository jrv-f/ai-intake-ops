"""Esquemas Pydantic v2 estrictos para ingesta, extracción y respuestas API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Categoria = Literal["FACTURACION", "SOPORTE_IT", "TURNOS", "RECLAMO", "CONSULTA"]
Prioridad = Literal["ALTA", "MEDIA", "BAJA"]
Sentimiento = Literal["NEGATIVO", "NEUTRO", "POSITIVO"]
EstadoTicket = Literal["NUEVO", "EN_PROCESO", "RESUELTO"]
CanalOrigen = Literal["webhook", "email", "whatsapp", "csv", "dashboard"]


class ExtractionResult(BaseModel):
    """Salida estructurada garantizada del pipeline de IA."""

    model_config = ConfigDict(extra="forbid")

    categoria: Categoria
    prioridad: Prioridad
    sentimiento: Sentimiento
    cliente_detectado: str = Field(min_length=1, max_length=160)
    cuit_o_email: str | None = Field(default=None, max_length=160)
    monto_ars: float | None = Field(default=None, ge=0)
    resumen: str = Field(min_length=5, max_length=280)
    accion_sugerida: str = Field(min_length=5, max_length=280)
    confianza: float = Field(ge=0.0, le=1.0)
    provider: str = Field(default="offline", max_length=40)


class IntakeRequest(BaseModel):
    """Payload de entrada para webhooks y formulario del dashboard."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source: CanalOrigen = "webhook"
    sender_name: str | None = Field(default=None, max_length=160)
    sender_contact: str | None = Field(default=None, max_length=160)
    subject: str | None = Field(default=None, max_length=200)
    message: str = Field(min_length=5, max_length=4000)
    idempotency_key: str | None = Field(default=None, max_length=128)


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    idempotency_key: str | None
    source: str
    sender_name: str | None
    sender_contact: str | None
    subject: str | None
    raw_message: str
    categoria: str
    prioridad: str
    sentimiento: str
    estado: str
    cliente_detectado: str
    cuit_o_email: str | None
    monto_ars: float | None
    resumen: str
    accion_sugerida: str
    confianza: float
    provider: str
    created_at: datetime
    updated_at: datetime


class IntakeResponse(BaseModel):
    deduplicated: bool = False
    ticket: TicketOut
    extraction: ExtractionResult


class TicketStatusUpdate(BaseModel):
    estado: EstadoTicket


class TicketStats(BaseModel):
    total: int
    alta_prioridad: int
    pendientes: int
    resueltos: int
    monto_total_ars: float
    por_categoria: dict[str, int]
    por_prioridad: dict[str, int]
    eval_accuracy: float | None = None


class CsvImportResponse(BaseModel):
    processed: int
    created: int
    deduplicated: int
    tickets: list[TicketOut]


class EvalCaseResult(BaseModel):
    case_id: str
    text: str
    expected_categoria: str
    predicted_categoria: str
    categoria_ok: bool
    expected_prioridad: str
    predicted_prioridad: str
    prioridad_ok: bool
    expected_monto_ars: float | None = None
    predicted_monto_ars: float | None = None
    monto_ok: bool
    passed: bool


class EvalRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    total_cases: int
    passed_cases: int
    categoria_accuracy: float
    prioridad_accuracy: float
    monto_accuracy: float
    overall_accuracy: float
    created_at: datetime
    details: list[EvalCaseResult] | None = None
