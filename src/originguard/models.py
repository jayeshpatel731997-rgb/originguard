"""Typed Phase 1 domain records; all represented parties and places are fictional."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal


DocumentKind = Literal[
    "commercial_invoice",
    "packing_list",
    "certificate_of_origin",
    "supplier_attestation",
    "bill_of_materials",
]
Disposition = Literal["release", "hold", "escalate"]
Severity = Literal["review", "hold"]


@dataclass(frozen=True, slots=True)
class Supplier:
    id: str
    name: str
    country_code: str
    fictional: bool = True


@dataclass(frozen=True, slots=True)
class OriginNode:
    id: str
    supplier_id: str
    parent_id: str | None
    tier: int
    entity_name: str
    region_code: str
    material: str
    fictional: bool = True


@dataclass(frozen=True, slots=True)
class Shipment:
    id: str
    po_number: str
    supplier_id: str
    scenario: str
    sector: str
    expected_disposition: Disposition
    expected_heightened_docs: bool = False


@dataclass(frozen=True, slots=True)
class EvidenceDocument:
    id: str
    shipment_id: str
    kind: DocumentKind
    filename: str
    content: str
    sha256: str


@dataclass(frozen=True, slots=True)
class WatchlistRule:
    id: str
    match_type: Literal["entity", "region"]
    match_value: str
    severity: Severity
    rationale: str
    fictional: bool


@dataclass(frozen=True, slots=True)
class SectorRule:
    id: str
    sector: str
    required_documents: tuple[DocumentKind, ...]
    rationale: str
    fictional: bool


@dataclass(frozen=True, slots=True)
class ScreeningMatch:
    rule_id: str
    origin_node_id: str
    match_type: Literal["entity", "region"]
    matched_value: str
    severity: Severity
    rationale: str


@dataclass(frozen=True, slots=True)
class SectorFlag:
    rule_id: str
    sector: str
    required_documents: tuple[DocumentKind, ...]
    rationale: str


@dataclass(frozen=True, slots=True)
class CompletenessResult:
    complete: bool
    required_documents: tuple[DocumentKind, ...]
    present_documents: tuple[DocumentKind, ...]
    missing_documents: tuple[DocumentKind, ...]
    invalid_document_ids: tuple[str, ...]
    invalid_origin_node_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Decision:
    disposition: Disposition
    rationale_codes: tuple[str, ...]
    rationale: str
    heightened_documentation: bool
    flagged: bool


@dataclass(frozen=True, slots=True)
class OriginFact:
    document_id: str
    field: Literal["seller", "origin_region", "attestation"]
    value: str
    extraction_method: Literal["deterministic_parser", "ai_structured"]


@dataclass(frozen=True, slots=True)
class EvidencePacket:
    shipment_id: str
    packet_hash: str
    canonical_json: str


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    token: str
    shipment_id: str
    packet_hash: str
    disposition: Disposition
    approver_id: str
    approved_at: str


@dataclass(frozen=True, slots=True)
class RecordedDecision:
    id: str
    shipment_id: str
    disposition: Disposition
    packet_hash: str
    version: int
    recorded_at: str


@dataclass(frozen=True, slots=True)
class SeedBundle:
    suppliers: tuple[Supplier, ...]
    origins: tuple[OriginNode, ...]
    shipments: tuple[Shipment, ...]
    documents: tuple[EvidenceDocument, ...]

    def as_dict(self) -> dict[str, list[dict[str, object]]]:
        return {
            "suppliers": [asdict(item) for item in self.suppliers],
            "origins": [asdict(item) for item in self.origins],
            "shipments": [asdict(item) for item in self.shipments],
            "documents": [asdict(item) for item in self.documents],
        }
