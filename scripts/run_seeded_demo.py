"""Run and record all four synthetic scenarios in a fresh demonstration database."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from originguard.repository import GovernanceRepository, requires_approval
from originguard.seed import build_seed_bundle, seed_database
from originguard.workflow import prepare_case


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("var/seeded-demo.db"))
    arguments = parser.parse_args()
    if arguments.database.exists():
        raise SystemExit(f"Refusing to overwrite existing governed data: {arguments.database}")
    seed_database(arguments.database)
    repository = GovernanceRepository(
        arguments.database, clock=lambda: "2026-07-01T12:05:00+00:00"
    )
    bundle = build_seed_bundle()
    results = []
    for index, shipment in enumerate(bundle.shipments, start=1):
        case = prepare_case(shipment.id, bundle)
        token = None
        if requires_approval(case.decision):
            token = repository.request_approval(
                shipment.id, case.decision, case.packet,
                f"synthetic-reviewer-{index}@example.test",
            ).token
        recorded = repository.record_decision(
            shipment.id, case.decision, case.packet,
            f"seeded-demo-{shipment.id}", 0, token,
        )
        results.append({"shipment_id": shipment.id, "disposition": recorded.disposition})
    complete = sum(
        prepare_case(shipment.id, bundle).completeness.complete
        for shipment in bundle.shipments
    )
    print(json.dumps({
        "notice": "FICTIONAL SYNTHETIC DEMO; NOT LEGAL OR CUSTOMS ADVICE",
        "results": results,
        "kpis": repository.decision_kpis(complete, len(bundle.shipments)),
    }, indent=2))


if __name__ == "__main__":
    main()
