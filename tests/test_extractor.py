"""Tests unitarios deterministas del extractor offline y parser ARS."""

import pytest

from ai_intake.extractor import extract_intake, parse_ars_amount
from ai_intake.schemas import ExtractionResult


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Total factura $845.000,50 vencida", 845000.5),
        ("Transferencia por ARS 320.000 recibida", 320000.0),
        ("Nota de crédito por $78.500", 78500.0),
        ("Sin monto mencionado en el mensaje", None),
        ("Reintegro de $192.400,00 urgente", 192400.0),
    ],
)
def test_parse_ars_amount(text: str, expected: float | None) -> None:
    assert parse_ars_amount(text) == expected


def test_extract_facturacion_alta_con_cuit() -> None:
    res = extract_intake(
        "Urgente: transferencia por $1.250.000,00 factura A-0001. CUIT 30714589234.",
        sender_name="Metalúrgica Sur S.R.L.",
    )
    assert isinstance(res, ExtractionResult)
    assert res.categoria == "FACTURACION"
    assert res.prioridad == "ALTA"
    assert res.monto_ars == 1250000.0
    assert res.cuit_o_email == "30-71458923-4"
    assert res.provider == "offline"
    assert 0.0 <= res.confianza <= 1.0


def test_extract_soporte_it_critico() -> None:
    res = extract_intake(
        "Crítico: el servidor de producción devuelve error 500 y la VPN está caída.",
        sender_contact="it@cliente.com.ar",
    )
    assert res.categoria == "SOPORTE_IT"
    assert res.prioridad == "ALTA"
    assert res.sentimiento == "NEGATIVO"
    assert res.cuit_o_email == "it@cliente.com.ar"


def test_extract_turnos() -> None:
    res = extract_intake("Buenos días, queremos coordinar un turno para demo el jueves.")
    assert res.categoria == "TURNOS"
    assert res.sentimiento == "POSITIVO"


def test_extract_reclamo() -> None:
    res = extract_intake("Reclamo formal: pedido roto con demora y faltante de cajas.")
    assert res.categoria == "RECLAMO"
    assert res.sentimiento == "NEGATIVO"


def test_extract_consulta_baja() -> None:
    res = extract_intake("Hola, solo consulta sin apuro: info de precios y catálogo.")
    assert res.categoria == "CONSULTA"
    assert res.prioridad == "BAJA"


def test_extract_schema_strictness() -> None:
    res = extract_intake("Consulta general sobre horarios de atención.")
    dumped = res.model_dump()
    assert set(dumped.keys()) == {
        "categoria",
        "prioridad",
        "sentimiento",
        "cliente_detectado",
        "cuit_o_email",
        "monto_ars",
        "resumen",
        "accion_sugerida",
        "confianza",
        "provider",
    }
