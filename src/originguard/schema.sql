PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS suppliers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    country_code TEXT NOT NULL CHECK(length(country_code) = 2),
    fictional INTEGER NOT NULL CHECK(fictional = 1)
);

CREATE TABLE IF NOT EXISTS origin_nodes (
    id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL REFERENCES suppliers(id),
    parent_id TEXT REFERENCES origin_nodes(id),
    tier INTEGER NOT NULL CHECK(tier >= 1),
    entity_name TEXT NOT NULL,
    region_code TEXT NOT NULL,
    material TEXT NOT NULL,
    fictional INTEGER NOT NULL CHECK(fictional = 1),
    UNIQUE(supplier_id, entity_name, material)
);

CREATE TABLE IF NOT EXISTS shipments (
    id TEXT PRIMARY KEY,
    po_number TEXT NOT NULL UNIQUE,
    supplier_id TEXT NOT NULL REFERENCES suppliers(id),
    scenario TEXT NOT NULL,
    sector TEXT NOT NULL,
    expected_disposition TEXT NOT NULL CHECK(expected_disposition IN ('release','hold','escalate')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_documents (
    id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL REFERENCES shipments(id),
    kind TEXT NOT NULL,
    filename TEXT NOT NULL,
    content TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
    UNIQUE(shipment_id, kind)
);

CREATE TABLE IF NOT EXISTS fictional_watchlist_rules (
    id TEXT PRIMARY KEY,
    match_type TEXT NOT NULL CHECK(match_type IN ('entity','region')),
    match_value TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('review','hold')),
    rationale TEXT NOT NULL,
    fictional INTEGER NOT NULL CHECK(fictional = 1)
);

CREATE TABLE IF NOT EXISTS sector_rules (
    id TEXT PRIMARY KEY,
    sector TEXT NOT NULL UNIQUE,
    required_documents_json TEXT NOT NULL,
    rationale TEXT NOT NULL,
    fictional INTEGER NOT NULL CHECK(fictional = 1)
);

CREATE TABLE IF NOT EXISTS shipment_versions (
    shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),
    version INTEGER NOT NULL DEFAULT 0 CHECK(version >= 0)
);

CREATE TABLE IF NOT EXISTS approval_tokens (
    token_hash TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL REFERENCES shipments(id),
    packet_hash TEXT NOT NULL CHECK(length(packet_hash) = 64),
    disposition TEXT NOT NULL CHECK(disposition IN ('release','hold','escalate')),
    approver_id TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    used_at TEXT
);

CREATE TABLE IF NOT EXISTS evidence_packets (
    packet_hash TEXT PRIMARY KEY CHECK(length(packet_hash) = 64),
    shipment_id TEXT NOT NULL REFERENCES shipments(id),
    packet_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL REFERENCES shipments(id),
    disposition TEXT NOT NULL CHECK(disposition IN ('release','hold','escalate')),
    packet_hash TEXT NOT NULL REFERENCES evidence_packets(packet_hash),
    approval_token_hash TEXT REFERENCES approval_tokens(token_hash),
    idempotency_key TEXT NOT NULL UNIQUE,
    request_hash TEXT NOT NULL CHECK(length(request_hash) = 64),
    recorded_at TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version >= 1)
);

CREATE TABLE IF NOT EXISTS audit_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    shipment_id TEXT REFERENCES shipments(id),
    event_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS evidence_packets_no_update
BEFORE UPDATE ON evidence_packets BEGIN SELECT RAISE(ABORT, 'evidence packets are immutable'); END;
CREATE TRIGGER IF NOT EXISTS evidence_packets_no_delete
BEFORE DELETE ON evidence_packets BEGIN SELECT RAISE(ABORT, 'evidence packets are immutable'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_update
BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete
BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_update
BEFORE UPDATE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
BEFORE DELETE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END;
