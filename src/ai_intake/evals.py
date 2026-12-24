"""Runner de evaluaciones deterministas sobre el dataset dorado."""

import json
from pathlib import Path

from sqlalchemy.orm import Session

from ai_intake.config import get_settings
from ai_intake.extractor import extract_intake
from ai_intake.models import EvalRun
from ai_intake.schemas import EvalCaseResult


def load_eval_cases(path: Path | None = None) -> list[dict]:
    cases_path = path or get_settings().eval_cases_path
    with cases_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def run_eval_suite(db: Session | None = None, cases_path: Path | None = None) -> dict:
    """Ejecuta los casos etiquetados y opcionalmente persiste la corrida en DB."""
    settings = get_settings()
    cases = load_eval_cases(cases_path)
    results: list[EvalCaseResult] = []

    cat_hits = 0
    prio_hits = 0
    monto_hits = 0
    passed = 0

    for item in cases:
        extraction = extract_intake(
            item["text"],
            sender_name=item.get("sender_name"),
            sender_contact=item.get("sender_contact"),
            subject=item.get("subject"),
            settings=settings,
        )
        cat_ok = extraction.categoria == item["expected_categoria"]
        prio_ok = extraction.prioridad == item["expected_prioridad"]

        exp_monto = item.get("expected_monto_ars")
        pred_monto = extraction.monto_ars
        if exp_monto is None:
            monto_ok = pred_monto is None
        else:
            monto_ok = pred_monto is not None and abs(pred_monto - float(exp_monto)) < 0.01

        case_passed = cat_ok and prio_ok and monto_ok
        cat_hits += int(cat_ok)
        prio_hits += int(prio_ok)
        monto_hits += int(monto_ok)
        passed += int(case_passed)

        results.append(
            EvalCaseResult(
                case_id=item["id"],
                text=item["text"],
                expected_categoria=item["expected_categoria"],
                predicted_categoria=extraction.categoria,
                categoria_ok=cat_ok,
                expected_prioridad=item["expected_prioridad"],
                predicted_prioridad=extraction.prioridad,
                prioridad_ok=prio_ok,
                expected_monto_ars=exp_monto,
                predicted_monto_ars=pred_monto,
                monto_ok=monto_ok,
                passed=case_passed,
            )
        )

    total = len(cases) or 1
    summary = {
        "provider": settings.ai_provider,
        "total_cases": len(cases),
        "passed_cases": passed,
        "categoria_accuracy": round((cat_hits / total) * 100, 1),
        "prioridad_accuracy": round((prio_hits / total) * 100, 1),
        "monto_accuracy": round((monto_hits / total) * 100, 1),
        "overall_accuracy": round((passed / total) * 100, 1),
        "details": [r.model_dump() for r in results],
    }

    if db is not None:
        record = EvalRun(
            provider=summary["provider"],
            total_cases=summary["total_cases"],
            passed_cases=summary["passed_cases"],
            categoria_accuracy=summary["categoria_accuracy"],
            prioridad_accuracy=summary["prioridad_accuracy"],
            monto_accuracy=summary["monto_accuracy"],
            overall_accuracy=summary["overall_accuracy"],
            details_json=json.dumps(summary["details"], ensure_ascii=False),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        summary["id"] = record.id
        summary["created_at"] = record.created_at

    return summary
