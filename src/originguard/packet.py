"""Canonical immutable evidence-packet assembly."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Iterable

from .models import (
    CompletenessResult,
    Decision,
    EvidenceDocument,
    EvidencePacket,
    OriginFact,
    OriginNode,
    ScreeningMatch,
    SectorFlag,
    Shipment,
)


def assemble_evidence_packet(
    shipment: Shipment,
    chain: Iterable[OriginNode],
    documents: Iterable[EvidenceDocument],
    facts: Iterable[OriginFact],
    matches: Iterable[ScreeningMatch],
    sector_flags: Iterable[SectorFlag],
    completeness: CompletenessResult,
    decision: Decision,
) -> EvidencePacket:
    payload = {
        "schema_version": "1.0",
        "synthetic_notice": "FICTIONAL SYNTHETIC DATA; LEARNING/DEMO ONLY; NOT LEGAL OR CUSTOMS ADVICE.",
        "shipment": asdict(shipment),
        "origin_chain": [asdict(item) for item in chain],
        "documents": [asdict(item) for item in documents],
        "extracted_facts": [asdict(item) for item in facts],
        "fictional_watchlist_matches": [asdict(item) for item in matches],
        "sector_flags": [asdict(item) for item in sector_flags],
        "completeness": asdict(completeness),
        "decision": asdict(decision),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    packet_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return EvidencePacket(shipment.id, packet_hash, canonical)
