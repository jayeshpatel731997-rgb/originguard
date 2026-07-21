"""One bounded orchestrator for the governed pre-import due-diligence loop."""

from __future__ import annotations

from dataclasses import dataclass

from .extraction import OriginFactExtractor, extract_origin_facts
from .models import (
    CompletenessResult,
    Decision,
    EvidenceDocument,
    EvidencePacket,
    OriginFact,
    OriginNode,
    ScreeningMatch,
    SectorFlag,
    SeedBundle,
    Shipment,
)
from .packet import assemble_evidence_packet
from .policy import (
    assess_evidence_completeness,
    check_high_priority_sector,
    decide_disposition,
    load_fictional_watchlist,
    load_sector_rules,
    screen_watchlist,
)


class ShipmentNotFound(LookupError):
    pass


@dataclass(frozen=True, slots=True)
class PreparedCase:
    shipment: Shipment
    chain: tuple[OriginNode, ...]
    documents: tuple[EvidenceDocument, ...]
    facts: tuple[OriginFact, ...]
    matches: tuple[ScreeningMatch, ...]
    sector_flags: tuple[SectorFlag, ...]
    completeness: CompletenessResult
    decision: Decision
    packet: EvidencePacket


def detect_inbound(po_or_shipment: str, bundle: SeedBundle) -> Shipment:
    needle = po_or_shipment.strip().casefold()
    matches = [
        shipment for shipment in bundle.shipments
        if shipment.id.casefold() == needle or shipment.po_number.casefold() == needle
    ]
    if len(matches) != 1:
        raise ShipmentNotFound(f"exactly one inbound shipment was required, found {len(matches)}")
    return matches[0]


def gather_origin_chain(shipment: Shipment, bundle: SeedBundle) -> tuple[OriginNode, ...]:
    chain = tuple(sorted(
        (node for node in bundle.origins if node.supplier_id == shipment.supplier_id),
        key=lambda node: (node.tier, node.id),
    ))
    if not chain:
        raise ShipmentNotFound(f"no origin chain exists for {shipment.id}")
    return chain


def prepare_case(
    po_or_shipment: str,
    bundle: SeedBundle,
    extractor: OriginFactExtractor | None = None,
) -> PreparedCase:
    """Run extraction and deterministic policy, stopping before consequential writes."""
    shipment = detect_inbound(po_or_shipment, bundle)
    chain = gather_origin_chain(shipment, bundle)
    documents = tuple(document for document in bundle.documents if document.shipment_id == shipment.id)
    facts = extract_origin_facts(documents, extractor)
    matches = screen_watchlist(chain, load_fictional_watchlist())
    sector_flags = check_high_priority_sector(shipment, load_sector_rules())
    completeness = assess_evidence_completeness(shipment, chain, documents, sector_flags)
    # Extracted facts are retained as evidence but never passed into disposition policy.
    decision = decide_disposition(matches, sector_flags, completeness)
    packet = assemble_evidence_packet(
        shipment, chain, documents, facts, matches, sector_flags, completeness, decision
    )
    return PreparedCase(
        shipment, chain, documents, facts, matches, sector_flags,
        completeness, decision, packet,
    )
