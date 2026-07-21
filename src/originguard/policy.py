"""Deterministic compliance-policy functions.

This module deliberately accepts typed facts only. It has no model client, prompt,
or free-text inference path; disposition is a pure function of explicit inputs.
"""

from __future__ import annotations

import hashlib
import json
from importlib.resources import files
from typing import Iterable

from .models import (
    CompletenessResult,
    Decision,
    DocumentKind,
    EvidenceDocument,
    OriginNode,
    ScreeningMatch,
    SectorFlag,
    SectorRule,
    Shipment,
    WatchlistRule,
)

BASE_REQUIRED_DOCUMENTS: tuple[DocumentKind, ...] = (
    "commercial_invoice",
    "packing_list",
    "certificate_of_origin",
    "supplier_attestation",
)


def _rule_payload(filename: str) -> list[dict[str, object]]:
    payload = json.loads(files("originguard.data").joinpath(filename).read_text("utf-8"))
    if "FICTIONAL" not in payload.get("notice", ""):
        raise ValueError(f"{filename} lacks its required FICTIONAL notice")
    rules = payload.get("rules")
    if not isinstance(rules, list) or not all(rule.get("fictional") is True for rule in rules):
        raise ValueError(f"{filename} contains unmarked or malformed rules")
    return rules


def load_fictional_watchlist() -> tuple[WatchlistRule, ...]:
    """Load only repository-owned rules that explicitly declare fictional status."""
    return tuple(WatchlistRule(**rule) for rule in _rule_payload("fictional_watchlist.json"))  # type: ignore[arg-type]


def load_sector_rules() -> tuple[SectorRule, ...]:
    rules = []
    for raw in _rule_payload("sector_rules.json"):
        item = dict(raw)
        item["required_documents"] = tuple(item["required_documents"])
        rules.append(SectorRule(**item))  # type: ignore[arg-type]
    return tuple(rules)


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def screen_watchlist(
    chain: Iterable[OriginNode], rules: Iterable[WatchlistRule]
) -> tuple[ScreeningMatch, ...]:
    """Perform normalized exact matches; fuzzy/model matching is intentionally absent."""
    matches: list[ScreeningMatch] = []
    for node in chain:
        for rule in rules:
            if not rule.fictional:
                raise ValueError("screen_watchlist accepts FICTIONAL rules only")
            candidate = node.entity_name if rule.match_type == "entity" else node.region_code
            if _normalized(candidate) == _normalized(rule.match_value):
                matches.append(
                    ScreeningMatch(
                        rule.id, node.id, rule.match_type, candidate,
                        rule.severity, rule.rationale,
                    )
                )
    return tuple(sorted(matches, key=lambda item: (item.rule_id, item.origin_node_id)))


def check_high_priority_sector(
    shipment: Shipment, rules: Iterable[SectorRule]
) -> tuple[SectorFlag, ...]:
    flags = []
    for rule in rules:
        if not rule.fictional:
            raise ValueError("check_high_priority_sector accepts FICTIONAL rules only")
        if _normalized(rule.sector) == _normalized(shipment.sector):
            flags.append(SectorFlag(rule.id, shipment.sector, rule.required_documents, rule.rationale))
    return tuple(sorted(flags, key=lambda item: item.rule_id))


def assess_evidence_completeness(
    shipment: Shipment,
    chain: Iterable[OriginNode],
    documents: Iterable[EvidenceDocument],
    sector_flags: Iterable[SectorFlag] = (),
) -> CompletenessResult:
    """Require a coherent origin chain and bound, content-addressed documents."""
    required = list(BASE_REQUIRED_DOCUMENTS)
    for flag in sector_flags:
        required.extend(flag.required_documents)
    required_tuple = tuple(dict.fromkeys(required))

    chain_tuple = tuple(chain)
    node_ids = {node.id for node in chain_tuple}
    invalid_nodes = [
        node.id
        for node in chain_tuple
        if node.supplier_id != shipment.supplier_id
        or (node.parent_id is not None and node.parent_id not in node_ids)
    ]
    if not chain_tuple:
        invalid_nodes.append("MISSING_ORIGIN_CHAIN")
    elif not any(node.tier == 1 and node.parent_id is None for node in chain_tuple):
        invalid_nodes.append("MISSING_TIER_1_ROOT")

    valid_kinds: set[DocumentKind] = set()
    invalid_ids: list[str] = []
    for document in documents:
        digest = hashlib.sha256(document.content.encode("utf-8")).hexdigest()
        valid = (
            document.shipment_id == shipment.id
            and bool(document.content.strip())
            and digest == document.sha256
        )
        if valid:
            valid_kinds.add(document.kind)
        else:
            invalid_ids.append(document.id)
    present = tuple(kind for kind in required_tuple if kind in valid_kinds)
    missing = tuple(kind for kind in required_tuple if kind not in valid_kinds)
    return CompletenessResult(
        complete=not missing and not invalid_ids and not invalid_nodes,
        required_documents=required_tuple,
        present_documents=present,
        missing_documents=missing,
        invalid_document_ids=tuple(sorted(invalid_ids)),
        invalid_origin_node_ids=tuple(sorted(invalid_nodes)),
    )


def decide_disposition(
    matches: Iterable[ScreeningMatch],
    sector_flags: Iterable[SectorFlag],
    completeness: CompletenessResult,
) -> Decision:
    """Apply fixed precedence: hold match, incomplete evidence, review match, release."""
    match_tuple = tuple(matches)
    sector_tuple = tuple(sector_flags)
    flagged = bool(match_tuple)
    heightened = bool(sector_tuple)
    if any(match.severity == "hold" for match in match_tuple):
        return Decision("hold", ("FICTIONAL_WATCHLIST_HOLD",), "A fictional hold-severity rule matched the disclosed origin chain.", heightened, flagged)
    if not completeness.complete:
        return Decision("escalate", ("INCOMPLETE_EVIDENCE",), "Required evidence is missing or invalid; request documentation.", heightened, flagged)
    if any(match.severity == "review" for match in match_tuple):
        return Decision("escalate", ("FICTIONAL_WATCHLIST_REVIEW",), "A fictional review-severity rule requires human escalation.", heightened, flagged)
    codes = ("HEIGHTENED_DOCUMENTATION_COMPLETE",) if heightened else ("EVIDENCE_COMPLETE_NO_MATCH",)
    rationale = "Heightened sector documentation is complete; no fictional watchlist rule matched." if heightened else "Required evidence is complete and no fictional watchlist rule matched."
    return Decision("release", codes, rationale, heightened, flagged)
