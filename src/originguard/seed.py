"""Reproducible synthetic seed and evidence-document generation."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from importlib.resources import files
from pathlib import Path

from .models import EvidenceDocument, OriginNode, SeedBundle, Shipment, Supplier

FIXED_CREATED_AT = "2026-07-01T12:00:00Z"


def _document(
    shipment_id: str, kind: str, body: str, sequence: int
) -> EvidenceDocument:
    """Create a stable document whose digest covers its exact synthetic content."""
    content = (
        "SYNTHETIC DOCUMENT — FICTIONAL PARTIES — LEARNING/DEMO ONLY\n"
        f"Shipment: {shipment_id}\nDocument type: {kind}\n{body.strip()}\n"
    )
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return EvidenceDocument(
        id=f"DOC-{sequence:03d}",
        shipment_id=shipment_id,
        kind=kind,  # type: ignore[arg-type] -- constrained by the private fixture calls.
        filename=f"{shipment_id.lower()}-{kind.replace('_', '-')}.txt",
        content=content,
        sha256=digest,
    )


def _documents() -> tuple[EvidenceDocument, ...]:
    document_sets = {
        "SHP-CLEAN-001": {
            "commercial_invoice": "Seller: Fictional Clear Harbor Textiles LLC.",
            "packing_list": "Contents: 80 cartons of woven cotton fabric.",
            "certificate_of_origin": "Declared origin region: AA-COAST.",
            "supplier_attestation": "Supplier attests its disclosed tier chain is complete.",
        },
        "SHP-FLAGGED-001": {
            "commercial_invoice": "Seller: Fictional Red Mesa Fibers Ltd.",
            "packing_list": "Contents: 60 bales of synthetic demonstration fiber.",
            "certificate_of_origin": "Declared origin region: XZ-NORTH.",
            "supplier_attestation": "Supplier discloses the fictional origin shown above.",
        },
        "SHP-INCOMPLETE-001": {
            "commercial_invoice": "Seller: Fictional Paper Kite Components Co.",
            "packing_list": "Contents: 24 cartons of electrical connectors.",
        },
        "SHP-SECTOR-001": {
            "commercial_invoice": "Seller: Fictional Sunward Modules Inc.",
            "packing_list": "Contents: 20 synthetic solar-module assemblies.",
            "certificate_of_origin": "Declared origin region: BB-SOUTH.",
            "supplier_attestation": "Supplier attests the tier chain is disclosed.",
            "bill_of_materials": "Materials: fictional polysilicon, glass, aluminum frame.",
        },
    }
    generated: list[EvidenceDocument] = []
    for shipment_id, documents in document_sets.items():
        for kind, body in documents.items():
            generated.append(_document(shipment_id, kind, body, len(generated) + 1))
    return tuple(generated)


def build_seed_bundle() -> SeedBundle:
    """Return the same four synthetic scenarios on every invocation."""
    suppliers = (
        Supplier("SUP-CLEAN", "Fictional Clear Harbor Textiles LLC", "AA"),
        Supplier("SUP-FLAGGED", "Fictional Red Mesa Fibers Ltd.", "XZ"),
        Supplier("SUP-INCOMPLETE", "Fictional Paper Kite Components Co.", "CC"),
        Supplier("SUP-SECTOR", "Fictional Sunward Modules Inc.", "BB"),
    )
    origins = (
        OriginNode("ORG-001", "SUP-CLEAN", None, 1, suppliers[0].name, "AA-COAST", "woven cotton"),
        OriginNode("ORG-002", "SUP-CLEAN", "ORG-001", 2, "Fictional Blue Loom Mill", "AA-INLAND", "cotton yarn"),
        OriginNode("ORG-003", "SUP-FLAGGED", None, 1, suppliers[1].name, "XZ-NORTH", "demonstration fiber"),
        OriginNode("ORG-004", "SUP-INCOMPLETE", None, 1, suppliers[2].name, "CC-EAST", "connectors"),
        OriginNode("ORG-005", "SUP-INCOMPLETE", "ORG-004", 2, "Fictional Lantern Metals", "CC-CENTRAL", "copper alloy"),
        OriginNode("ORG-006", "SUP-SECTOR", None, 1, suppliers[3].name, "BB-SOUTH", "solar modules"),
        OriginNode("ORG-007", "SUP-SECTOR", "ORG-006", 2, "Fictional Bright Quartz Works", "BB-WEST", "polysilicon"),
    )
    shipments = (
        Shipment("SHP-CLEAN-001", "PO-1001", "SUP-CLEAN", "clean_release", "textiles", "release"),
        Shipment("SHP-FLAGGED-001", "PO-1002", "SUP-FLAGGED", "fictional_watchlist_hold", "textiles", "hold"),
        Shipment("SHP-INCOMPLETE-001", "PO-1003", "SUP-INCOMPLETE", "missing_evidence", "electronics", "escalate"),
        Shipment("SHP-SECTOR-001", "PO-1004", "SUP-SECTOR", "priority_sector", "solar_components", "release", True),
    )
    return SeedBundle(suppliers, origins, shipments, _documents())


def _load_rules(filename: str) -> list[dict[str, object]]:
    payload = json.loads(files("originguard.data").joinpath(filename).read_text("utf-8"))
    if "FICTIONAL" not in payload.get("notice", ""):
        raise ValueError(f"{filename} must carry an explicit FICTIONAL notice")
    rules = payload.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError(f"{filename} must contain non-empty rules")
    if not all(rule.get("fictional") is True for rule in rules):
        raise ValueError(f"every {filename} rule must be marked fictional")
    return rules


def seed_database(path: str | Path) -> Path:
    """Create or refresh Phase 1 fixture rows in a SQLite database transaction."""
    database_path = Path(path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    schema = files("originguard").joinpath("schema.sql").read_text("utf-8")
    bundle = build_seed_bundle()
    with sqlite3.connect(database_path) as connection:
        connection.executescript(schema)
        # Seed data is a canonical fixed fixture, so remove stale fixture rows in
        # reverse dependency order before inserting the current bundle.
        for table in (
            "evidence_documents",
            "shipment_versions",
            "shipments",
            "origin_nodes",
            "suppliers",
            "fictional_watchlist_rules",
            "sector_rules",
        ):
            connection.execute(f"DELETE FROM {table}")
        connection.executemany(
            "INSERT INTO suppliers VALUES (:id,:name,:country_code,:fictional)",
            bundle.as_dict()["suppliers"],
        )
        # Parent rows appear before children, preserving the self-reference invariant.
        connection.executemany(
            "INSERT INTO origin_nodes VALUES (:id,:supplier_id,:parent_id,:tier,:entity_name,:region_code,:material,:fictional)",
            bundle.as_dict()["origins"],
        )
        connection.executemany(
            "INSERT INTO shipments VALUES (:id,:po_number,:supplier_id,:scenario,:sector,:expected_disposition,:created_at)",
            ({**row, "created_at": FIXED_CREATED_AT} for row in bundle.as_dict()["shipments"]),
        )
        connection.executemany(
            "INSERT INTO evidence_documents VALUES (:id,:shipment_id,:kind,:filename,:content,:sha256)",
            bundle.as_dict()["documents"],
        )
        connection.executemany(
            "INSERT INTO fictional_watchlist_rules VALUES (:id,:match_type,:match_value,:severity,:rationale,:fictional)",
            _load_rules("fictional_watchlist.json"),
        )
        sector_rules = [
            {**rule, "required_documents_json": json.dumps(rule.pop("required_documents"), separators=(",", ":"))}
            for rule in _load_rules("sector_rules.json")
        ]
        connection.executemany(
            "INSERT INTO sector_rules VALUES (:id,:sector,:required_documents_json,:rationale,:fictional)",
            sector_rules,
        )
        connection.executemany(
            "INSERT OR IGNORE INTO shipment_versions(shipment_id, version) VALUES (?, 0)",
            ((shipment.id,) for shipment in bundle.shipments),
        )
    return database_path
