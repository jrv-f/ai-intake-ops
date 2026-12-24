"""Tests del runner de evaluaciones sobre el golden dataset."""

from fastapi.testclient import TestClient

from ai_intake.evals import load_eval_cases, run_eval_suite


def test_eval_dataset_has_15_cases() -> None:
    cases = load_eval_cases()
    assert len(cases) == 15


def test_eval_suite_accuracy_above_90_percent() -> None:
    summary = run_eval_suite()
    assert summary["total_cases"] == 15
    assert summary["overall_accuracy"] >= 90.0
    assert summary["categoria_accuracy"] >= 90.0
    assert summary["monto_accuracy"] == 100.0


def test_eval_api_run_and_latest(client: TestClient) -> None:
    res = client.post("/api/evals/run")
    assert res.status_code == 200
    body = res.json()
    assert body["total_cases"] == 15
    assert body["overall_accuracy"] >= 90.0
    assert len(body["details"]) == 15

    latest = client.get("/api/evals/latest")
    assert latest.status_code == 200
    assert latest.json()["id"] == body["id"]
