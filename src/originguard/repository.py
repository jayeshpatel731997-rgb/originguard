"""SQLite governance store for approvals, immutable packets, decisions, and audit."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path

from .models import ApprovalGrant, Decision, EvidencePacket, RecordedDecision


class GovernanceError(RuntimeError):
    pass


class ApprovalRequired(GovernanceError):
    pass


class InvalidApproval(GovernanceError):
    pass


class IdempotencyConflict(GovernanceError):
    pass


class ConcurrencyConflict(GovernanceError):
    pass


RESERVED_APPROVERS = frozenset({"system", "auto", "automation", "agent", "originguard", "anonymous"})


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def requires_approval(decision: Decision) -> bool:
    return decision.disposition in {"hold", "escalate"} or (decision.disposition == "release" and decision.flagged)


def _validate_packet(packet: EvidencePacket, decision: Decision) -> dict[str, object]:
    calculated = hashlib.sha256(packet.canonical_json.encode("utf-8")).hexdigest()
    if calculated != packet.packet_hash:
        raise GovernanceError("packet content does not match its hash")
    try:
        payload = json.loads(packet.canonical_json)
    except json.JSONDecodeError as exc:
        raise GovernanceError("packet is not valid JSON") from exc
    normalized_decision = json.loads(json.dumps(asdict(decision), sort_keys=True))
    if payload.get("decision") != normalized_decision:
        raise GovernanceError("packet decision does not match the recording request")
    shipment_payload = payload.get("shipment")
    if not isinstance(shipment_payload, dict) or shipment_payload.get("id") != packet.shipment_id:
        raise GovernanceError("packet payload is not bound to its shipment")
    return payload


def _is_reserved_approver(actor: str) -> bool:
    words = {word for word in re.split(r"[^a-z0-9]+", actor.casefold()) if word}
    return bool(words & RESERVED_APPROVERS)


class GovernanceRepository:
    def __init__(self, path: str | Path, clock: Callable[[], str] = _utc_now):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(files("originguard").joinpath("schema.sql").read_text("utf-8"))

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def emit_audit(self, event_type: str, actor_id: str, payload: dict[str, object], shipment_id: str | None = None) -> str:
        event_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO audit_events(event_id,shipment_id,event_type,actor_id,payload_json,occurred_at) VALUES (?,?,?,?,?,?)",
                (event_id, shipment_id, event_type, actor_id, json.dumps(payload, sort_keys=True), self.clock()),
            )
        return event_id

    def request_approval(self, shipment_id: str, decision: Decision, packet: EvidencePacket, approver_id: str) -> ApprovalGrant:
        actor = " ".join(approver_id.split())
        if not actor or _is_reserved_approver(actor):
            raise InvalidApproval("approval requires an attributable human approver")
        if packet.shipment_id != shipment_id:
            raise InvalidApproval("packet is not bound to the shipment")
        _validate_packet(packet, decision)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        approved_at = self.clock()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO approval_tokens VALUES (?,?,?,?,?,?,NULL)",
                (token_hash, shipment_id, packet.packet_hash, decision.disposition, actor, approved_at),
            )
            self._insert_audit(connection, "approval_granted", actor, {"packet_hash": packet.packet_hash, "disposition": decision.disposition}, shipment_id)
        return ApprovalGrant(token, shipment_id, packet.packet_hash, decision.disposition, actor, approved_at)

    def record_decision(
        self,
        shipment_id: str,
        decision: Decision,
        packet: EvidencePacket,
        idempotency_key: str,
        expected_version: int,
        approval_token: str | None = None,
    ) -> RecordedDecision:
        if not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        if packet.shipment_id != shipment_id:
            raise GovernanceError("packet is not bound to the shipment")
        packet_payload = _validate_packet(packet, decision)
        request_payload = {
            "shipment_id": shipment_id,
            "disposition": decision.disposition,
            "packet_hash": packet.packet_hash,
            "expected_version": expected_version,
        }
        request_hash = hashlib.sha256(json.dumps(request_payload, sort_keys=True).encode()).hexdigest()
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT * FROM decisions WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise IdempotencyConflict("idempotency key was already used for another request")
                connection.rollback()
                return self._record_from_row(existing)

            version_row = connection.execute("SELECT version FROM shipment_versions WHERE shipment_id = ?", (shipment_id,)).fetchone()
            if version_row is None:
                raise GovernanceError("unknown shipment")
            if version_row["version"] != expected_version:
                raise ConcurrencyConflict(f"expected version {expected_version}, found {version_row['version']}")

            approval_hash = None
            packet_is_flagged = bool(packet_payload.get("fictional_watchlist_matches"))
            approval_needed = decision.disposition in {"hold", "escalate"} or (
                decision.disposition == "release" and (packet_is_flagged or decision.flagged)
            )
            if approval_needed:
                if not approval_token:
                    raise ApprovalRequired("this disposition requires attributable approval")
                approval_hash = hashlib.sha256(approval_token.encode()).hexdigest()
                approval = connection.execute("SELECT * FROM approval_tokens WHERE token_hash = ?", (approval_hash,)).fetchone()
                if not approval or approval["used_at"] is not None:
                    raise InvalidApproval("approval token is unknown or already used")
                if (approval["shipment_id"], approval["packet_hash"], approval["disposition"]) != (shipment_id, packet.packet_hash, decision.disposition):
                    raise InvalidApproval("approval token is not bound to this shipment, packet, and disposition")
                connection.execute("UPDATE approval_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL", (self.clock(), approval_hash))

            connection.execute(
                "INSERT OR IGNORE INTO evidence_packets VALUES (?,?,?,?)",
                (packet.packet_hash, shipment_id, packet.canonical_json, self.clock()),
            )
            new_version = expected_version + 1
            decision_id = str(uuid.uuid4())
            recorded_at = self.clock()
            connection.execute(
                "INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)",
                (decision_id, shipment_id, decision.disposition, packet.packet_hash, approval_hash, idempotency_key, request_hash, recorded_at, new_version),
            )
            updated = connection.execute(
                "UPDATE shipment_versions SET version = ? WHERE shipment_id = ? AND version = ?",
                (new_version, shipment_id, expected_version),
            )
            if updated.rowcount != 1:
                raise ConcurrencyConflict("shipment version changed during recording")
            self._insert_audit(connection, "decision_recorded", "governed_loop", {"decision_id": decision_id, "packet_hash": packet.packet_hash, "disposition": decision.disposition, "version": new_version}, shipment_id)
            connection.commit()
            return RecordedDecision(decision_id, shipment_id, decision.disposition, packet.packet_hash, new_version, recorded_at)
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def escalate(self, shipment_id: str, reason: str, actor_id: str) -> str:
        if not reason.strip():
            raise ValueError("escalation reason is required")
        return self.emit_audit("shipment_escalated", actor_id, {"reason": reason}, shipment_id)

    def shipment_version(self, shipment_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT version FROM shipment_versions WHERE shipment_id = ?", (shipment_id,)
            ).fetchone()
        if row is None:
            raise GovernanceError("unknown shipment")
        return int(row["version"])

    def latest_decision(self, shipment_id: str) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id,disposition,packet_hash,recorded_at,version FROM decisions WHERE shipment_id = ? ORDER BY version DESC LIMIT 1",
                (shipment_id,),
            ).fetchone()
        return dict(row) if row else None

    def audit_trail(self, shipment_id: str | None = None) -> list[dict[str, object]]:
        query = "SELECT sequence,event_id,shipment_id,event_type,actor_id,payload_json,occurred_at FROM audit_events"
        parameters: tuple[str, ...] = ()
        if shipment_id is not None:
            query += " WHERE shipment_id = ?"
            parameters = (shipment_id,)
        query += " ORDER BY sequence DESC"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            {**dict(row), "payload": json.loads(row["payload_json"])}
            for row in rows
        ]

    def decision_kpis(self, evidence_complete: int, total_shipments: int) -> dict[str, float | int | None]:
        """Compute transparent portfolio KPIs from retained records and fixed fixtures."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT d.disposition,d.approval_token_hash,d.recorded_at,s.created_at "
                "FROM decisions d JOIN shipments s ON s.id=d.shipment_id"
            ).fetchall()
        recorded = len(rows)
        cycle_seconds = []
        for row in rows:
            recorded_at = datetime.fromisoformat(str(row["recorded_at"]).replace("Z", "+00:00"))
            created_at = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
            cycle_seconds.append(max(0.0, (recorded_at - created_at).total_seconds()))
        def percentage(count: int, denominator: int) -> float:
            return round((count / denominator) * 100, 1) if denominator else 0.0
        auto_cleared = sum(
            row["disposition"] == "release" and row["approval_token_hash"] is None for row in rows
        )
        escalated = sum(row["disposition"] == "escalate" for row in rows)
        held = sum(row["disposition"] == "hold" for row in rows)
        return {
            "evidence_completeness_rate_pct": percentage(evidence_complete, total_shipments),
            "average_decision_cycle_seconds": round(sum(cycle_seconds) / recorded, 1) if recorded else None,
            "auto_cleared_pct": percentage(auto_cleared, recorded),
            "escalated_pct": percentage(escalated, recorded),
            "held_pct": percentage(held, recorded),
            "recorded_decisions": recorded,
            "total_shipments": total_shipments,
        }

    def _insert_audit(self, connection: sqlite3.Connection, event_type: str, actor_id: str, payload: dict[str, object], shipment_id: str) -> None:
        connection.execute(
            "INSERT INTO audit_events(event_id,shipment_id,event_type,actor_id,payload_json,occurred_at) VALUES (?,?,?,?,?,?)",
            (str(uuid.uuid4()), shipment_id, event_type, actor_id, json.dumps(payload, sort_keys=True), self.clock()),
        )

    @staticmethod
    def _record_from_row(row: sqlite3.Row) -> RecordedDecision:
        return RecordedDecision(row["id"], row["shipment_id"], row["disposition"], row["packet_hash"], row["version"], row["recorded_at"])
