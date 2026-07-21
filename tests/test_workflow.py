from __future__ import annotations

import json
import hashlib
import sqlite3
from dataclasses import replace

import pytest

from originguard.models import OriginFact
from originguard.repository import (
    ApprovalRequired,
    ConcurrencyConflict,
    GovernanceError,
    GovernanceRepository,
    IdempotencyConflict,
    InvalidApproval,
    requires_approval,
)
from originguard.seed import build_seed_bundle, seed_database
from originguard.workflow import detect_inbound, prepare_case


def _repository(tmp_path):
    path = tmp_path / "governance.db"
    seed_database(path)
    return path, GovernanceRepository(path, clock=lambda: "2026-07-01T12:00:00+00:00")


def test_detect_and_prepare_clean_case_without_api_key() -> None:
    bundle = build_seed_bundle()
    assert detect_inbound("po-1001", bundle).id == "SHP-CLEAN-001"
    case = prepare_case("SHP-CLEAN-001", bundle)
    assert case.decision.disposition == "release"
    assert case.facts
    assert {fact.extraction_method for fact in case.facts} == {"deterministic_parser"}
    assert json.loads(case.packet.canonical_json)["synthetic_notice"].startswith("FICTIONAL")


def test_ai_extractor_output_cannot_change_deterministic_decision() -> None:
    def misleading_extractor(documents):
        return (OriginFact(documents[0].id, "origin_region", "XZ-NORTH", "ai_structured"),)

    case = prepare_case("SHP-CLEAN-001", build_seed_bundle(), misleading_extractor)
    assert case.facts[0].value == "XZ-NORTH"
    assert case.decision.disposition == "release"
    assert case.matches == ()


def test_hold_cannot_record_without_attributable_approval(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    case = prepare_case("SHP-FLAGGED-001", build_seed_bundle())
    with pytest.raises(ApprovalRequired):
        repository.record_decision(case.shipment.id, case.decision, case.packet, "hold-1", 0)
    with pytest.raises(InvalidApproval):
        repository.request_approval(case.shipment.id, case.decision, case.packet, "  SYSTEM  ")
    with pytest.raises(InvalidApproval):
        repository.request_approval(case.shipment.id, case.decision, case.packet, "automation-service")


def test_approval_is_bound_single_use_and_idempotent_retry_is_safe(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    case = prepare_case("SHP-FLAGGED-001", build_seed_bundle())
    grant = repository.request_approval(case.shipment.id, case.decision, case.packet, "reviewer@example.test")
    first = repository.record_decision(case.shipment.id, case.decision, case.packet, "hold-1", 0, grant.token)
    retry = repository.record_decision(case.shipment.id, case.decision, case.packet, "hold-1", 0, grant.token)
    assert retry == first
    with pytest.raises(InvalidApproval, match="already used"):
        repository.record_decision(case.shipment.id, case.decision, case.packet, "hold-2", 1, grant.token)


def test_idempotency_key_rejects_changed_request(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    clean = prepare_case("SHP-CLEAN-001", build_seed_bundle())
    repository.record_decision(clean.shipment.id, clean.decision, clean.packet, "same-key", 0)
    with pytest.raises(IdempotencyConflict):
        repository.record_decision(clean.shipment.id, clean.decision, clean.packet, "same-key", 1)


def test_optimistic_concurrency_rejects_stale_version(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    clean = prepare_case("SHP-CLEAN-001", build_seed_bundle())
    repository.record_decision(clean.shipment.id, clean.decision, clean.packet, "clean-1", 0)
    with pytest.raises(ConcurrencyConflict):
        repository.record_decision(clean.shipment.id, clean.decision, clean.packet, "clean-2", 0)


def test_packet_hash_and_decision_binding_are_verified(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    clean = prepare_case("SHP-CLEAN-001", build_seed_bundle())
    bad_packet = replace(clean.packet, canonical_json=clean.packet.canonical_json + " ")
    with pytest.raises(GovernanceError, match="hash"):
        repository.record_decision(clean.shipment.id, clean.decision, bad_packet, "bad", 0)


def test_flagged_release_signal_cannot_bypass_approval_when_match_array_is_empty(tmp_path) -> None:
    _, repository = _repository(tmp_path)
    clean = prepare_case("SHP-CLEAN-001", build_seed_bundle())
    flagged_decision = replace(clean.decision, flagged=True)
    payload = json.loads(clean.packet.canonical_json)
    payload["decision"]["flagged"] = True
    payload["fictional_watchlist_matches"] = []
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    forged_packet = replace(
        clean.packet,
        canonical_json=canonical,
        packet_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )
    with pytest.raises(ApprovalRequired):
        repository.record_decision(clean.shipment.id, flagged_decision, forged_packet, "flagged-release", 0)


def test_packet_decision_and_audit_rows_are_database_immutable(tmp_path) -> None:
    path, repository = _repository(tmp_path)
    clean = prepare_case("SHP-CLEAN-001", build_seed_bundle())
    repository.record_decision(clean.shipment.id, clean.decision, clean.packet, "clean-1", 0)
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("UPDATE evidence_packets SET packet_json = '{}' ")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("DELETE FROM decisions")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("DELETE FROM audit_events")


def test_escalation_appends_attributable_audit_event(tmp_path) -> None:
    path, repository = _repository(tmp_path)
    repository.escalate("SHP-INCOMPLETE-001", "Request certificate of origin", "analyst@example.test")
    with sqlite3.connect(path) as connection:
        row = connection.execute("SELECT event_type, actor_id FROM audit_events").fetchone()
    assert row == ("shipment_escalated", "analyst@example.test")


def test_all_four_scenarios_prepare_approve_when_needed_and_record(tmp_path) -> None:
    path, repository = _repository(tmp_path)
    bundle = build_seed_bundle()
    recorded = []
    for index, shipment in enumerate(bundle.shipments, start=1):
        case = prepare_case(shipment.id, bundle)
        token = None
        if requires_approval(case.decision):
            token = repository.request_approval(
                shipment.id, case.decision, case.packet, f"reviewer-{index}@example.test"
            ).token
        recorded.append(
            repository.record_decision(
                shipment.id, case.decision, case.packet, f"scenario-{index}", 0, token
            )
        )
    assert [item.disposition for item in recorded] == ["release", "hold", "escalate", "release"]
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM evidence_packets").fetchone()[0] == 4
        assert connection.execute("SELECT count(*) FROM decisions").fetchone()[0] == 4
        assert connection.execute("SELECT count(*) FROM audit_events WHERE event_type='approval_granted'").fetchone()[0] == 2
