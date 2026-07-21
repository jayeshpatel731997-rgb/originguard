from __future__ import annotations

from fastapi.testclient import TestClient

from originguard.api import create_app


def _client(tmp_path) -> TestClient:
    return TestClient(create_app(tmp_path / "api.db"))


def test_health_queue_and_case_detail_contract(tmp_path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/api/health").json() == {
            "status": "ok", "data_mode": "synthetic_fictional"
        }
        queue = client.get("/api/shipments")
        assert queue.status_code == 200
        assert len(queue.json()) == 4
        detail = client.get("/api/shipments/SHP-SECTOR-001")
        assert detail.status_code == 200
        body = detail.json()
        assert body["decision"]["disposition"] == "release"
        assert body["decision"]["heightened_documentation"] is True
        assert body["completeness"]["complete"] is True
        assert body["packet"]["packet_hash"]


def test_api_enforces_approval_and_exposes_append_only_audit(tmp_path) -> None:
    with _client(tmp_path) as client:
        denied = client.post(
            "/api/shipments/SHP-FLAGGED-001/decision",
            json={"idempotency_key": "flagged-attempt", "expected_version": 0},
        )
        assert denied.status_code == 403

        reserved = client.post(
            "/api/shipments/SHP-FLAGGED-001/approval",
            json={"approver_id": "automation-service"},
        )
        assert reserved.status_code == 422

        approval = client.post(
            "/api/shipments/SHP-FLAGGED-001/approval",
            json={"approver_id": "reviewer@example.test"},
        )
        assert approval.status_code == 200
        recorded = client.post(
            "/api/shipments/SHP-FLAGGED-001/decision",
            json={
                "idempotency_key": "flagged-approved",
                "expected_version": 0,
                "approval_token": approval.json()["token"],
            },
        )
        assert recorded.status_code == 200
        assert recorded.json()["disposition"] == "hold"

        audit = client.get("/api/audit", params={"shipment_id": "SHP-FLAGGED-001"}).json()
        assert [event["event_type"] for event in audit] == ["decision_recorded", "approval_granted"]
        assert all("token" not in event["payload"] for event in audit)


def test_api_reports_optimistic_concurrency_conflict(tmp_path) -> None:
    with _client(tmp_path) as client:
        first = client.post(
            "/api/shipments/SHP-CLEAN-001/decision",
            json={"idempotency_key": "clean-first", "expected_version": 0},
        )
        assert first.status_code == 200
        stale = client.post(
            "/api/shipments/SHP-CLEAN-001/decision",
            json={"idempotency_key": "clean-stale", "expected_version": 0},
        )
        assert stale.status_code == 409


def test_unknown_shipment_is_not_found(tmp_path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/api/shipments/SHP-DOES-NOT-EXIST")
        assert response.status_code == 404


def test_kpis_are_computed_from_current_records(tmp_path) -> None:
    with _client(tmp_path) as client:
        before = client.get("/api/kpis").json()
        assert before["evidence_completeness_rate_pct"] == 75.0
        assert before["recorded_decisions"] == 0
        assert before["average_decision_cycle_seconds"] is None
        assert client.post(
            "/api/shipments/SHP-CLEAN-001/decision",
            json={"idempotency_key": "clean-for-kpis", "expected_version": 0},
        ).status_code == 200
        after = client.get("/api/kpis").json()
        assert after["recorded_decisions"] == 1
        assert after["auto_cleared_pct"] == 100.0
