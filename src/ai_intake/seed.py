"""Script idempotente de carga inicial con casos realistas de PyMEs argentinas."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_intake.db import SessionLocal, init_db
from ai_intake.evals import run_eval_suite
from ai_intake.extractor import extract_intake
from ai_intake.models import EvalRun, Ticket, WebhookEvent

SEED_CASES = [
    {
        "idempotency_key": "seed-001",
        "source": "email",
        "sender_name": "Metalúrgica Sur S.R.L.",
        "sender_contact": "pagos@metalurgicasur.com.ar",
        "subject": "Factura A vencida - Pago urgente",
        "message": (
            "Urgente: enviamos comprobante de transferencia por $845.000,50 correspondiente "
            "a la factura A-0004-000182. CUIT 30-71458923-4. Necesitamos imputación hoy."
        ),
        "estado": "EN_PROCESO",
    },
    {
        "idempotency_key": "seed-002",
        "source": "webhook",
        "sender_name": "Estudio Contable Vega",
        "sender_contact": "it@estudiovega.com.ar",
        "subject": "Error 500 en API de facturación",
        "message": (
            "Crítico: el servidor de producción devuelve error 500 y timeout en el webhook "
            "de AFIP desde las 09:15. Estamos bloqueados para emitir comprobantes."
        ),
        "estado": "NUEVO",
    },
    {
        "idempotency_key": "seed-003",
        "source": "whatsapp",
        "sender_name": "Distribuidora Norte S.A.",
        "sender_contact": "compras@distribuidoranorte.com.ar",
        "subject": "Coordinar turno de retiro",
        "message": (
            "Buenos días, queremos coordinar turno para visita técnica y retiro de mercadería "
            "el próximo martes por la mañana. Gracias."
        ),
        "estado": "NUEVO",
    },
    {
        "idempotency_key": "seed-004",
        "source": "email",
        "sender_name": "Ferretería Central S.R.L.",
        "sender_contact": "reclamos@ferreteriacentral.com.ar",
        "subject": "Reclamo por mercadería faltante",
        "message": (
            "Reclamo formal: el pedido #4821 llegó con demora y faltante de 4 cajas en mal estado. "
            "Es inaceptable, necesitamos devolución o reintegro de $192.400 urgente."
        ),
        "estado": "EN_PROCESO",
    },
    {
        "idempotency_key": "seed-005",
        "source": "dashboard",
        "sender_name": "Café del Parque",
        "sender_contact": "hola@cafedelparque.com.ar",
        "subject": "Consulta por planes mensuales",
        "message": (
            "Hola, solo consulta sin apuro: queríamos info sobre precios de planes mensuales "
            "y requisitos para contratar el servicio."
        ),
        "estado": "RESUELTO",
    },
    {
        "idempotency_key": "seed-006",
        "source": "email",
        "sender_name": "Logística Pampeana S.A.",
        "sender_contact": "tesoreria@logisticapampeana.com.ar",
        "subject": "Retención y recibo de pago",
        "message": (
            "Adjuntamos orden de compra y recibo de transferencia por ARS 320.000 correspondiente "
            "al abono mensual. CUIT 30-68912345-7."
        ),
        "estado": "RESUELTO",
    },
    {
        "idempotency_key": "seed-007",
        "source": "webhook",
        "sender_name": "Clínica San Martín",
        "sender_contact": "sistemas@clinicasanmartin.com.ar",
        "subject": "VPN caída en sucursal",
        "message": (
            "La VPN de la sucursal oeste está caída y no funciona el login al sistema de turnos. "
            "Necesitamos asistencia de soporte IT urgente."
        ),
        "estado": "NUEVO",
    },
    {
        "idempotency_key": "seed-008",
        "source": "whatsapp",
        "sender_name": "Estudio Jurídico Morales",
        "sender_contact": "agenda@estudiomorales.com.ar",
        "subject": "Reprogramar demo",
        "message": (
            "Buen día, ¿podemos reprogramar la demo y reunión de agenda para el jueves "
            "en horario de tarde? Gracias por la predisposición."
        ),
        "estado": "NUEVO",
    },
    {
        "idempotency_key": "seed-009",
        "source": "email",
        "sender_name": "Textil Andina S.A.S.",
        "sender_contact": "finanzas@textilandina.com.ar",
        "subject": "Nota de crédito por diferencia",
        "message": (
            "Solicitamos nota de crédito por $78.500 en la factura B-0002-004190 "
            "por diferencia de precio acordada. CUIT 33-71998877-2."
        ),
        "estado": "RESUELTO",
    },
    {
        "idempotency_key": "seed-010",
        "source": "dashboard",
        "sender_name": "Bazar Moderno",
        "sender_contact": "contacto@bazarmoderno.com.ar",
        "subject": "Catálogo mayorista",
        "message": (
            "Hola, nos interesa recibir el catálogo mayorista y lista de precios actualizada "
            "para evaluar una compra el próximo mes."
        ),
        "estado": "NUEVO",
    },
]


def seed_database(db: Session) -> int:
    """Inserta los casos de ejemplo de forma idempotente y corre una evaluación inicial."""
    created = 0
    for item in SEED_CASES:
        existing = db.scalar(
            select(Ticket).where(Ticket.idempotency_key == item["idempotency_key"])
        )
        if existing:
            continue
        ext = extract_intake(
            item["message"],
            sender_name=item["sender_name"],
            sender_contact=item["sender_contact"],
            subject=item["subject"],
        )
        ticket = Ticket(
            idempotency_key=item["idempotency_key"],
            source=item["source"],
            sender_name=item["sender_name"],
            sender_contact=item["sender_contact"],
            subject=item["subject"],
            raw_message=item["message"],
            categoria=ext.categoria,
            prioridad=ext.prioridad,
            sentimiento=ext.sentimiento,
            estado=item["estado"],
            cliente_detectado=ext.cliente_detectado,
            cuit_o_email=ext.cuit_o_email,
            monto_ars=ext.monto_ars,
            resumen=ext.resumen,
            accion_sugerida=ext.accion_sugerida,
            confianza=ext.confianza,
            provider=ext.provider,
        )
        db.add(ticket)
        db.flush()
        db.add(
            WebhookEvent(
                ticket_id=ticket.id,
                idempotency_key=item["idempotency_key"],
                source=item["source"],
                deduplicated=0,
                payload_json=json.dumps(item, ensure_ascii=False),
            )
        )
        created += 1

    db.commit()

    has_eval = db.scalar(select(EvalRun.id).limit(1))
    if not has_eval:
        run_eval_suite(db=db)

    return created


def main() -> None:
    init_db()
    with SessionLocal() as db:
        count = seed_database(db)
        print(f"Seed completado: {count} tickets nuevos creados.")


if __name__ == "__main__":
    main()
