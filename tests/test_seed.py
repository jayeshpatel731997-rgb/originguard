from __future__ import annotations

import hashlib
import sqlite3

from originguard.seed import build_seed_bundle, seed_database


def test_seed_has_four_distinct_required_scenarios() -> None:
    bundle = build_seed_bundle()
    assert len(bundle.shipments) == 4
    assert {item.expected_disposition for item in bundle.shipments} == {"release", "hold", "escalate"}
    sector = next(item for item in bundle.shipments if item.scenario == "priority_sector")
    assert sector.expected_heightened_docs is True


def test_every_party_and_origin_is_explicitly_fictional() -> None:
    bundle = build_seed_bundle()
    assert all(item.fictional and item.name.startswith("Fictional ") for item in bundle.suppliers)
    assert all(item.fictional and item.entity_name.startswith("Fictional ") for item in bundle.origins)


def test_documents_are_reproducible_and_content_addressed() -> None:
    first = build_seed_bundle().documents
    second = build_seed_bundle().documents
    assert first == second
    assert all("SYNTHETIC DOCUMENT" in document.content for document in first)
    assert all(hashlib.sha256(document.content.encode()).hexdigest() == document.sha256 for document in first)


def test_incomplete_scenario_intentionally_omits_origin_evidence() -> None:
    documents = [d.kind for d in build_seed_bundle().documents if d.shipment_id == "SHP-INCOMPLETE-001"]
    assert set(documents) == {"commercial_invoice", "packing_list"}


def test_database_seed_is_repeatable_and_enforces_foreign_keys(tmp_path) -> None:
    path = tmp_path / "demo.db"
    seed_database(path)
    seed_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        assert connection.execute("SELECT count(*) FROM shipments").fetchone()[0] == 4
        assert connection.execute("SELECT count(*) FROM fictional_watchlist_rules WHERE fictional = 1").fetchone()[0] == 2
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_reseed_removes_stale_fixture_rows(tmp_path) -> None:
    path = tmp_path / "demo.db"
    seed_database(path)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO suppliers VALUES ('SUP-STALE','Fictional Stale Fixture','ZZ',1)"
        )
    seed_database(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT count(*) FROM suppliers WHERE id = 'SUP-STALE'"
        ).fetchone()[0] == 0
