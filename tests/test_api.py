"""Tests de integración de la API FastAPI."""

import io

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["provider"] == "offline"


def test_dashboard_serves_html(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert "AI Intake Ops" in res.text


def test_intake_creates_ticket_and_stats(client: TestClient) -> None:
    payload = {
        "source": "webhook",
        "sender_name": "Acme S.A.",
        "sender_contact": "pagos@acme.com.ar",
        "subject": "Factura A",
        "message": "Urgente: enviamos comprobante por $650.000 de la factura A-0001.",
        "idempotency_key": "wh-001",
    }
    res = client.post("/api/intake", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["deduplicated"] is False
    assert data["ticket"]["categoria"] == "FACTURACION"
    assert data["ticket"]["prioridad"] == "ALTA"
    assert data["ticket"]["monto_ars"] == 650000.0

    stats = client.get("/api/stats").json()
    assert stats["total"] == 1
    assert stats["alta_prioridad"] == 1
    assert stats["pendientes"] == 1


def test_intake_idempotency_deduplicates(client: TestClient) -> None:
    payload = {
        "source": "webhook",
        "sender_name": "Cliente Duplicado",
        "message": "Consulta de precios y planes disponibles.",
        "idempotency_key": "dup-key-123",
    }
    first = client.post("/api/intake", json=payload)
    second = client.post("/api/intake", json=payload)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["deduplicated"] is False
    assert second.json()["deduplicated"] is True
    assert first.json()["ticket"]["id"] == second.json()["ticket"]["id"]

    tickets = client.get("/api/tickets").json()
    assert len(tickets) == 1


def test_ticket_status_update_and_filter(client: TestClient) -> None:
    created = client.post(
        "/api/intake",
        json={"message": "La VPN está caída y no funciona el login.", "source": "email"},
    ).json()["ticket"]

    patch = client.patch(f"/api/tickets/{created['id']}", json={"estado": "RESUELTO"})
    assert patch.status_code == 200
    assert patch.json()["estado"] == "RESUELTO"

    filtered = client.get("/api/tickets?estado=RESUELTO&categoria=SOPORTE_IT").json()
    assert len(filtered) == 1
    assert filtered[0]["id"] == created["id"]


def test_ticket_not_found(client: TestClient) -> None:
    assert client.get("/api/tickets/99999").status_code == 404
    assert client.patch("/api/tickets/99999", json={"estado": "RESUELTO"}).status_code == 404


def test_csv_batch_import_and_export(client: TestClient) -> None:
    csv_content = (
        "sender_name,message,idempotency_key\n"
        "Alpha S.R.L.,Adjuntamos factura por $120.000 para pago,csv-1\n"
        "Beta S.A.,Queremos coordinar turno para demo,csv-2\n"
        "Alpha S.R.L.,Adjuntamos factura por $120.000 para pago,csv-1\n"
    )
    res = client.post(
        "/api/intake/csv",
        files={"file": ("lote.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["processed"] == 3
    assert body["created"] == 2
    assert body["deduplicated"] == 1

    export_res = client.get("/api/tickets/export")
    assert export_res.status_code == 200
    assert "text/csv" in export_res.headers["content-type"]
    lines = export_res.text.strip().splitlines()
    assert len(lines) == 3  # header + 2 tickets
