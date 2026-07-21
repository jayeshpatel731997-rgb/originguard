from __future__ import annotations

from dataclasses import replace

import pytest

from originguard.models import WatchlistRule
from originguard.policy import (
    assess_evidence_completeness,
    check_high_priority_sector,
    decide_disposition,
    load_fictional_watchlist,
    load_sector_rules,
    screen_watchlist,
)
from originguard.seed import build_seed_bundle


def _evaluate(shipment_id: str):
    bundle = build_seed_bundle()
    shipment = next(item for item in bundle.shipments if item.id == shipment_id)
    chain = tuple(item for item in bundle.origins if item.supplier_id == shipment.supplier_id)
    documents = tuple(item for item in bundle.documents if item.shipment_id == shipment.id)
    matches = screen_watchlist(chain, load_fictional_watchlist())
    sector_flags = check_high_priority_sector(shipment, load_sector_rules())
    completeness = assess_evidence_completeness(shipment, chain, documents, sector_flags)
    return matches, sector_flags, completeness, decide_disposition(matches, sector_flags, completeness)


@pytest.mark.parametrize(
    ("shipment_id", "disposition", "heightened"),
    [
        ("SHP-CLEAN-001", "release", False),
        ("SHP-FLAGGED-001", "hold", False),
        ("SHP-INCOMPLETE-001", "escalate", False),
        ("SHP-SECTOR-001", "release", True),
    ],
)
def test_seeded_scenarios_follow_deterministic_policy(
    shipment_id: str, disposition: str, heightened: bool
) -> None:
    _, _, _, decision = _evaluate(shipment_id)
    assert decision.disposition == disposition
    assert decision.heightened_documentation is heightened


def test_flagged_hold_has_precedence_over_completeness() -> None:
    matches, flags, completeness, decision = _evaluate("SHP-FLAGGED-001")
    assert len(matches) == 2  # fictional entity and fictional region both match
    assert completeness.complete is True
    assert decision.disposition == "hold"
    assert decision.flagged is True


def test_high_priority_sector_requires_bill_of_materials() -> None:
    bundle = build_seed_bundle()
    shipment = next(item for item in bundle.shipments if item.id == "SHP-SECTOR-001")
    documents = tuple(
        item for item in bundle.documents
        if item.shipment_id == shipment.id and item.kind != "bill_of_materials"
    )
    flags = check_high_priority_sector(shipment, load_sector_rules())
    chain = tuple(item for item in bundle.origins if item.supplier_id == shipment.supplier_id)
    result = assess_evidence_completeness(shipment, chain, documents, flags)
    decision = decide_disposition((), flags, result)
    assert result.complete is False
    assert result.missing_documents == ("bill_of_materials",)
    assert decision.disposition == "escalate"


def test_tampered_document_cannot_false_pass_completeness() -> None:
    bundle = build_seed_bundle()
    shipment = next(item for item in bundle.shipments if item.id == "SHP-CLEAN-001")
    documents = [item for item in bundle.documents if item.shipment_id == shipment.id]
    documents[0] = replace(documents[0], content=documents[0].content + "tampered")
    chain = tuple(item for item in bundle.origins if item.supplier_id == shipment.supplier_id)
    result = assess_evidence_completeness(shipment, chain, documents)
    assert result.complete is False
    assert documents[0].id in result.invalid_document_ids
    assert documents[0].kind in result.missing_documents


def test_document_for_another_shipment_cannot_satisfy_requirement() -> None:
    bundle = build_seed_bundle()
    shipment = next(item for item in bundle.shipments if item.id == "SHP-INCOMPLETE-001")
    foreign_origin = next(
        item for item in bundle.documents
        if item.shipment_id == "SHP-CLEAN-001" and item.kind == "certificate_of_origin"
    )
    own = [item for item in bundle.documents if item.shipment_id == shipment.id]
    chain = tuple(item for item in bundle.origins if item.supplier_id == shipment.supplier_id)
    result = assess_evidence_completeness(shipment, chain, [*own, foreign_origin])
    assert result.complete is False
    assert "certificate_of_origin" in result.missing_documents
    assert foreign_origin.id in result.invalid_document_ids


def test_nonfictional_rule_is_rejected_at_tool_boundary() -> None:
    chain = build_seed_bundle().origins[:1]
    rule = WatchlistRule("REAL-001", "region", "AA-COAST", "hold", "not allowed", False)
    with pytest.raises(ValueError, match="FICTIONAL"):
        screen_watchlist(chain, (rule,))


def test_complete_documents_cannot_mask_missing_origin_chain() -> None:
    bundle = build_seed_bundle()
    shipment = next(item for item in bundle.shipments if item.id == "SHP-CLEAN-001")
    documents = tuple(item for item in bundle.documents if item.shipment_id == shipment.id)
    result = assess_evidence_completeness(shipment, (), documents)
    assert result.complete is False
    assert result.invalid_origin_node_ids == ("MISSING_ORIGIN_CHAIN",)
    assert decide_disposition((), (), result).disposition == "escalate"
