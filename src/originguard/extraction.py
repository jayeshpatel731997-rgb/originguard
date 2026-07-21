"""Bounded origin-fact extraction; the deterministic parser is the no-key default."""

from __future__ import annotations

from typing import Iterable, Protocol

from .models import EvidenceDocument, OriginFact


class OriginFactExtractor(Protocol):
    """Interface for an optional structured AI adapter introduced outside policy."""

    def __call__(self, documents: tuple[EvidenceDocument, ...]) -> tuple[OriginFact, ...]: ...


def extract_origin_facts(
    documents: Iterable[EvidenceDocument],
    extractor: OriginFactExtractor | None = None,
) -> tuple[OriginFact, ...]:
    """Extract typed facts with an injectable provider or deterministic line parser."""
    document_tuple = tuple(documents)
    if extractor is not None:
        facts = extractor(document_tuple)
        if not all(fact.extraction_method == "ai_structured" for fact in facts):
            raise ValueError("an injected extractor must label facts ai_structured")
        return facts

    prefixes = {
        "Seller:": "seller",
        "Declared origin region:": "origin_region",
        "Supplier attests": "attestation",
        "Supplier discloses": "attestation",
    }
    facts: list[OriginFact] = []
    for document in document_tuple:
        for line in document.content.splitlines():
            for prefix, field in prefixes.items():
                if line.startswith(prefix):
                    value = line[len(prefix):].strip(" .") if line.startswith(prefix + " ") else line.strip(" .")
                    facts.append(OriginFact(document.id, field, value, "deterministic_parser"))  # type: ignore[arg-type]
                    break
    return tuple(facts)
