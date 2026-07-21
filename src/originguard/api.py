"""FastAPI surface for the synthetic governed-review workflow."""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as ApiPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .repository import (
    ApprovalRequired,
    ConcurrencyConflict,
    GovernanceError,
    GovernanceRepository,
    IdempotencyConflict,
    InvalidApproval,
)
from .seed import build_seed_bundle, seed_database
from .workflow import PreparedCase, ShipmentNotFound, prepare_case


class ApprovalRequest(BaseModel):
    approver_id: str = Field(min_length=3, max_length=120)


class RecordRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=120)
    expected_version: int = Field(ge=0)
    approval_token: str | None = None


def _case_payload(case: PreparedCase, repository: GovernanceRepository) -> dict[str, object]:
    return {
        **asdict(case),
        "version": repository.shipment_version(case.shipment.id),
        "latest_record": repository.latest_decision(case.shipment.id),
        "approval_required": case.decision.disposition in {"hold", "escalate"}
        or (case.decision.disposition == "release" and case.decision.flagged),
    }


def create_app(database_path: str | Path | None = None) -> FastAPI:
    path = Path(database_path or os.getenv("ORIGINGUARD_DB", "var/originguard.db"))
    if not path.exists():
        seed_database(path)
    repository = GovernanceRepository(path)
    bundle = build_seed_bundle()
    app = FastAPI(
        title="OriginGuard API",
        version="0.1.0",
        description="FICTIONAL synthetic portfolio prototype; not legal or customs advice.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[os.getenv("ORIGINGUARD_UI_ORIGIN", "http://localhost:5173")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.state.repository = repository
    app.state.bundle = bundle

    def get_case(shipment_id: str) -> PreparedCase:
        try:
            return prepare_case(shipment_id, bundle)
        except ShipmentNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "data_mode": "synthetic_fictional"}

    @app.get("/api/shipments")
    def shipments() -> list[dict[str, object]]:
        payload = []
        for shipment in bundle.shipments:
            case = prepare_case(shipment.id, bundle)
            payload.append({
                "shipment": asdict(case.shipment),
                "decision": asdict(case.decision),
                "completeness": asdict(case.completeness),
                "match_count": len(case.matches),
                "sector_flag_count": len(case.sector_flags),
                "version": repository.shipment_version(shipment.id),
                "latest_record": repository.latest_decision(shipment.id),
            })
        return payload

    @app.get("/api/shipments/{shipment_id}")
    def shipment_detail(shipment_id: Annotated[str, ApiPath(min_length=3)]) -> dict[str, object]:
        return _case_payload(get_case(shipment_id), repository)

    @app.post("/api/shipments/{shipment_id}/approval")
    def approve(shipment_id: str, request: ApprovalRequest) -> dict[str, object]:
        case = get_case(shipment_id)
        try:
            return asdict(repository.request_approval(
                shipment_id, case.decision, case.packet, request.approver_id
            ))
        except InvalidApproval as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/shipments/{shipment_id}/decision")
    def record(shipment_id: str, request: RecordRequest) -> dict[str, object]:
        case = get_case(shipment_id)
        try:
            return asdict(repository.record_decision(
                shipment_id, case.decision, case.packet, request.idempotency_key,
                request.expected_version, request.approval_token,
            ))
        except ApprovalRequired as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except InvalidApproval as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except IdempotencyConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ConcurrencyConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except GovernanceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/audit")
    def audit(shipment_id: str | None = None) -> list[dict[str, object]]:
        return repository.audit_trail(shipment_id)

    @app.get("/api/kpis")
    def kpis() -> dict[str, float | int | None]:
        cases = [prepare_case(shipment.id, bundle) for shipment in bundle.shipments]
        return repository.decision_kpis(
            sum(case.completeness.complete for case in cases), len(cases)
        )

    static_directory = Path(os.getenv("ORIGINGUARD_STATIC_DIR", "frontend/dist"))
    if static_directory.is_dir():
        # Mounted last so the API routes retain precedence in the single-container image.
        app.mount("/", StaticFiles(directory=static_directory, html=True), name="frontend")

    return app


app = create_app()
