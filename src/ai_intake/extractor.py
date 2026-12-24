"""Pipeline de extracción y clasificación estructurada con proveedores intercambiables."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ai_intake.config import Settings, get_settings
from ai_intake.schemas import Categoria, ExtractionResult, Prioridad, Sentimiento

_CUIT_RE = re.compile(r"\b(?:20|23|24|27|30|33|34)-?\d{8}-?\d\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_AMOUNT_RE = re.compile(
    r"(?:\$|ARS\s*|ars\s*)(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)",
    re.IGNORECASE,
)

_COMPANY_RE = re.compile(
    r"\b([A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚáéíóúÑñ0-9&\.\s]{2,40}?"
    r"(?:S\.?A\.?|S\.?R\.?L\.?|S\.?A\.?S\.?|Studio|Logística|Tech|Labs))\b"
)

_CATEGORY_KEYWORDS: dict[Categoria, tuple[str, ...]] = {
    "SOPORTE_IT": (
        "caído",
        "caida",
        "servidor",
        "vpn",
        "error 500",
        "no funciona",
        "sistema",
        "login",
        "contraseña",
        "password",
        "api",
        "webhook",
        "timeout",
        "bug",
        "impresora",
        "red",
        "base de datos",
        "deploy",
    ),
    "FACTURACION": (
        "factura",
        "facturación",
        "comprobante",
        "afip",
        "arca",
        "cuit",
        "transferencia",
        "pago",
        "cobro",
        "nota de crédito",
        "recibo",
        "vencimiento",
        "presupuesto",
        "orden de compra",
        "proveedor",
        "retención",
    ),
    "TURNOS": (
        "turno",
        "reunión",
        "reunion",
        "agenda",
        "demo",
        "coordinar",
        "reprogramar",
        "cita",
        "horario",
        "disponibilidad",
        "visita técnica",
    ),
    "RECLAMO": (
        "reclamo",
        "queja",
        "demora",
        "incumplimiento",
        "roto",
        "dañado",
        "mal estado",
        "faltante",
        "devolución",
        "reintegro",
        "estafa",
        "inaceptable",
        "cancelar servicio",
        "urgente solución",
    ),
    "CONSULTA": (
        "consulta",
        "información",
        "info",
        "precio",
        "plan",
        "planes",
        "cómo",
        "como",
        "requisitos",
        "catálogo",
        "horario de atención",
    ),
}

_HIGH_PRIORITY_TERMS = (
    "urgente",
    "crítico",
    "critico",
    "caído",
    "caida",
    "producción",
    "bloqueado",
    "inaceptable",
    "inmediato",
    "hoy mismo",
    "error 500",
    "sin servicio",
    "duplicado",
    "cobro indebido",
    "reclamo",
)

_LOW_PRIORITY_TERMS = (
    "cuando puedan",
    "sin apuro",
    "solo consulta",
    "info",
    "catálogo",
    "folleto",
    "próximo mes",
    "gracias por",
)

_NEGATIVE_TERMS = (
    "no funciona",
    "caído",
    "error",
    "reclamo",
    "queja",
    "demora",
    "urgente",
    "inaceptable",
    "problema",
    "duplicado",
    "faltante",
    "roto",
    "cancelar",
    "mal estado",
    "bloqueado",
)

_POSITIVE_TERMS = (
    "gracias",
    "excelente",
    "perfecto",
    "muy buen",
    "genial",
    "felicitaciones",
    "conforme",
    "buen día",
    "buenos días",
)

_SUGGESTED_ACTIONS: dict[tuple[Categoria, Prioridad], str] = {
    ("FACTURACION", "ALTA"): "Escalar a Administración/Tesorería para conciliación inmediata.",
    ("FACTURACION", "MEDIA"): "Verificar comprobante en ERP y emitir respuesta en menos de 24h.",
    ("FACTURACION", "BAJA"): "Enviar detalle de facturación o presupuesto por email.",
    ("SOPORTE_IT", "ALTA"): "Abrir incidente P1 en guardia técnica y notificar estado al cliente.",
    ("SOPORTE_IT", "MEDIA"): "Asignar ticket a Mesa de Ayuda N2 para diagnóstico y seguimiento.",
    ("SOPORTE_IT", "BAJA"): "Registrar en cola de soporte estándar y responder con guía.",
    ("TURNOS", "ALTA"): "Confirmar disponibilidad en agenda hoy mismo y enviar invitación.",
    ("TURNOS", "MEDIA"): "Proponer 2 franjas horarias en agenda y confirmar por canal origen.",
    ("TURNOS", "BAJA"): "Enviar link de calendario para autogestión de turno.",
    ("RECLAMO", "ALTA"): "Contactar al cliente por teléfono, abrir seguimiento y ofrecer solución.",
    ("RECLAMO", "MEDIA"): "Auditar el caso con Operaciones y enviar respuesta formal en 24h.",
    ("RECLAMO", "BAJA"): "Registrar feedback en CRM y agradecer el reporte.",
    ("CONSULTA", "ALTA"): "Responder con propuesta comercial prioritaria hoy.",
    ("CONSULTA", "MEDIA"): "Enviar información de planes/servicios y ofrecer demo breve.",
    ("CONSULTA", "BAJA"): "Compartir documentación o catálogo comercial estándar.",
}


def parse_ars_amount(text: str) -> float | None:
    """Extrae el primer monto en ARS manejando formato argentino (1.250.000,50)."""
    match = _AMOUNT_RE.search(text)
    if not match:
        return None
    raw = match.group(1).strip()
    if "," in raw and "." in raw:
        normalized = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        normalized = raw.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        normalized = raw.replace(".", "")
    else:
        normalized = raw
    try:
        value = round(float(normalized), 2)
    except ValueError:
        return None
    return value if value >= 0 else None


def _normalize_cuit_or_email(text: str, sender_contact: str | None) -> str | None:
    cuit = _CUIT_RE.search(text)
    if cuit:
        digits = re.sub(r"\D", "", cuit.group(0))
        if len(digits) == 11:
            return f"{digits[:2]}-{digits[2:10]}-{digits[10]}"
    email = _EMAIL_RE.search(text)
    if email:
        return email.group(0).lower()
    if sender_contact:
        return sender_contact.strip()
    return None


def _detect_client(text: str, sender_name: str | None, contact: str | None) -> str:
    if sender_name and sender_name.strip():
        return sender_name.strip()[:160]
    company = _COMPANY_RE.search(text)
    if company:
        return company.group(1).strip()[:160]
    if contact and "@" in contact:
        domain = contact.split("@", 1)[1].split(".")[0]
        return domain.replace("-", " ").title()
    return "Cliente sin identificar"


def _classify_offline(
    message: str,
    sender_name: str | None = None,
    sender_contact: str | None = None,
    subject: str | None = None,
) -> ExtractionResult:
    full_text = f"{subject or ''} {message}".strip()
    lowered = full_text.lower()

    scores: dict[Categoria, int] = {
        cat: sum(1 for kw in kws if kw in lowered) for cat, kws in _CATEGORY_KEYWORDS.items()
    }
    best_cat: Categoria = max(scores, key=lambda c: scores[c])
    best_score = scores[best_cat]
    if best_score == 0:
        best_cat = "CONSULTA"

    high_hits = sum(1 for term in _HIGH_PRIORITY_TERMS if term in lowered)
    low_hits = sum(1 for term in _LOW_PRIORITY_TERMS if term in lowered)
    monto_ars = parse_ars_amount(full_text)

    if high_hits > 0 or (best_cat == "SOPORTE_IT" and "error" in lowered):
        prioridad: Prioridad = "ALTA"
    elif low_hits > 0 and best_cat in ("CONSULTA", "TURNOS"):
        prioridad = "BAJA"
    elif best_cat == "FACTURACION" and monto_ars is not None and monto_ars >= 500_000:
        prioridad = "ALTA"
    elif best_cat in ("CONSULTA", "TURNOS") and high_hits == 0:
        prioridad = "BAJA" if "precio" in lowered or "catálogo" in lowered else "MEDIA"
    else:
        prioridad = "MEDIA"

    neg_hits = sum(1 for t in _NEGATIVE_TERMS if t in lowered)
    pos_hits = sum(1 for t in _POSITIVE_TERMS if t in lowered)
    if neg_hits > pos_hits:
        sentimiento: Sentimiento = "NEGATIVO"
    elif pos_hits > neg_hits:
        sentimiento = "POSITIVO"
    else:
        sentimiento = "NEUTRO"

    cuit_o_email = _normalize_cuit_or_email(full_text, sender_contact)
    cliente = _detect_client(full_text, sender_name, cuit_o_email)

    clean_summary = " ".join(full_text.split())
    if len(clean_summary) > 155:
        clean_summary = clean_summary[:152].rstrip() + "..."
    resumen = clean_summary if len(clean_summary) >= 5 else "Solicitud operativa recibida."

    confianza = min(0.97, round(0.68 + best_score * 0.09 + (0.04 if cuit_o_email else 0.0), 2))
    accion = _SUGGESTED_ACTIONS[(best_cat, prioridad)]

    return ExtractionResult(
        categoria=best_cat,
        prioridad=prioridad,
        sentimiento=sentimiento,
        cliente_detectado=cliente,
        cuit_o_email=cuit_o_email,
        monto_ars=monto_ars,
        resumen=resumen,
        accion_sugerida=accion,
        confianza=confianza,
        provider="offline",
    )


def _build_llm_prompt(message: str, sender_name: str | None, subject: str | None) -> str:
    return (
        "Extraé un JSON estricto en español con las claves: "
        "categoria (FACTURACION|SOPORTE_IT|TURNOS|RECLAMO|CONSULTA), "
        "prioridad (ALTA|MEDIA|BAJA), sentimiento (NEGATIVO|NEUTRO|POSITIVO), "
        "cliente_detectado, cuit_o_email (string o null), monto_ars (number o null), "
        "resumen (<=280 chars), accion_sugerida (<=280 chars), confianza (0..1).\n"
        f"Remitente: {sender_name or 'N/A'}\n"
        f"Asunto: {subject or 'N/A'}\n"
        f"Mensaje: {message}"
    )


def _call_openai(
    message: str, sender_name: str | None, subject: str | None, cfg: Settings
) -> dict[str, Any]:
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {cfg.openai_api_key}"},
        json={
            "model": cfg.openai_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": "Sos un asistente de triage operativo. Respondé solo JSON válido.",
                },
                {"role": "user", "content": _build_llm_prompt(message, sender_name, subject)},
            ],
        },
        timeout=20.0,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def _call_anthropic(
    message: str, sender_name: str | None, subject: str | None, cfg: Settings
) -> dict[str, Any]:
    response = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": cfg.anthropic_api_key,
            "anthropic-version": "2023-06-01",
        },
        json={
            "model": cfg.anthropic_model,
            "max_tokens": 512,
            "temperature": 0,
            "messages": [
                {"role": "user", "content": _build_llm_prompt(message, sender_name, subject)}
            ],
        },
        timeout=20.0,
    )
    response.raise_for_status()
    text = response.json()["content"][0]["text"]
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


def extract_intake(
    message: str,
    *,
    sender_name: str | None = None,
    sender_contact: str | None = None,
    subject: str | None = None,
    settings: Settings | None = None,
) -> ExtractionResult:
    """Ejecuta extracción estructurada usando el proveedor configurado con fallback seguro."""
    cfg = settings or get_settings()

    if cfg.ai_provider == "openai" and cfg.openai_api_key:
        try:
            payload = _call_openai(message, sender_name, subject, cfg)
            payload["provider"] = f"openai:{cfg.openai_model}"
            return ExtractionResult.model_validate(payload)
        except Exception:
            pass

    if cfg.ai_provider == "anthropic" and cfg.anthropic_api_key:
        try:
            payload = _call_anthropic(message, sender_name, subject, cfg)
            payload["provider"] = f"anthropic:{cfg.anthropic_model}"
            return ExtractionResult.model_validate(payload)
        except Exception:
            pass

    return _classify_offline(
        message=message,
        sender_name=sender_name,
        sender_contact=sender_contact,
        subject=subject,
    )
