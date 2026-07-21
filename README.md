SYNTHETIC, NON-COMMERCIAL PORTFOLIO PROTOTYPE, learning/demo only, no customers, only synthetic data and FICTIONAL watchlists, NOT legal or customs advice. Monetization content is analysis, not an offer.

# OriginGuard

OriginGuard is a governed pre-import supplier due-diligence and evidence-packet agent. It demonstrates how an importer-facing workflow can collect a component-origin chain, parse supplier attestations, apply deterministic screening and documentation rules, require attributable human approval for consequential actions, and retain an auditable decision packet.

> **FICTIONAL DATA NOTICE:** Every supplier, entity, region, watchlist entry, sector rule, shipment, purchase order, and document bundled here is invented. The repository contains **no UFLPA Entity List content**, sanctioned-entity data, customer data, or proprietary trade data.
>
> **NOT LEGAL OR CUSTOMS ADVICE:** This software does not determine legal admissibility, replace counsel, communicate with CBP, or represent a production compliance program.

![OriginGuard clean release review](screenshots/01-clean-release.png)

## Why this workflow matters

CBP describes importer obligations to exercise reasonable care, understand where and how goods are produced, and provide sufficient documentation for admissibility review. OriginGuard translates that public workflow shape into a bounded technical prototype: prepare evidence before an inbound shipment clears, make policy execution inspectable, and preserve the human decision trail. See CBP's [Forced Labor Frequently Asked Questions](https://www.cbp.gov/trade/forced-labor/frequently-asked-questions) and [UFLPA overview](https://www.help.cbp.gov/s/article/Article1842) for authoritative public context.

The project is a portfolio demonstration of trade-security engineering and governed automation. Its national-importance framing concerns stronger, more auditable technical infrastructure for forced-labor compliance. Any EB2-NIW or immigration strategy must be evaluated by a qualified attorney.

## Deliberate boundaries

- **Evidence and disposition, not supplier-risk scoring.** The output is a retained evidence packet plus `release`, `hold`, or `escalate`; there is no numeric supplier score.
- **Not TraceReady or FSMA 204.** This models forced-labor/import documentation, not food traceability.
- **Not drawback, claims, or money recovery.** No refund, tariff, or claims workflow is implemented.
- **No autonomous compliance decision.** Optional structured AI may extract typed facts only. Deterministic code owns screening, completeness, sector flags, and disposition.
- **No live government or proprietary integrations.** All rules are repository-owned and explicitly fictional.

## Governed loop

```mermaid
flowchart LR
  A["Detect inbound PO"] --> B["Gather tiered origin chain"]
  B --> C["Extract typed facts"]
  C --> D["Deterministic fictional screening"]
  D --> E["Deterministic evidence checks"]
  E --> F["Release / hold / escalate"]
  F --> G["Canonical evidence packet"]
  G --> H{"Consequential?"}
  H -- "yes" --> I["Attributable human approval"]
  H -- "no" --> J["Idempotent record"]
  I --> J
  J --> K["Immutable packet + append-only audit"]
```

The AI boundary is intentionally narrow: `extract_origin_facts` accepts an injectable structured extractor, but defaults to a no-key deterministic parser. Extracted facts are retained in the packet and are never passed to `decide_disposition`.

## Four fixed-seed scenarios

| Shipment | Synthetic condition | Deterministic result | Governance |
|---|---|---|---|
| `SHP-CLEAN-001` | Complete evidence, no fictional match | Release | Records without consequential approval |
| `SHP-FLAGGED-001` | Fictional entity and region matches | Hold | Human approval required |
| `SHP-INCOMPLETE-001` | Certificate and attestation absent | Escalate | Human approval required |
| `SHP-SECTOR-001` | Fictional priority-sector rule | Release with heightened documentation | Bill of materials required |

## Controls that are enforced

- Exact, normalized deterministic watchlist and region matching.
- Content-addressed documents and canonical SHA-256 evidence packets.
- Approval tokens bound to shipment, packet hash, disposition, and attributable approver.
- Reserved or automated identities cannot approve; tokens are one-use.
- Idempotency keys reject payload drift and safely replay identical requests.
- Optimistic shipment versions reject stale writers.
- SQLite triggers reject packet/decision mutation and audit update/deletion.
- Tool failures are explicit typed exceptions or HTTP `4xx` responses.

SQLite is used for the offline demo. Persistence is isolated behind `GovernanceRepository`; transactions, foreign keys, explicit schema constraints, and portable SQL types keep the model suitable for a future Postgres adapter without claiming one is implemented.

## Run locally

Prerequisites: Python 3.12 and Node.js 22.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
cd frontend && npm ci && cd ..
```

Run the API and UI in separate terminals:

```bash
uvicorn originguard.api:app --reload
cd frontend && npm run dev
```

Open `http://localhost:5173`. FastAPI documentation is at `http://localhost:8000/docs`.

### Offline container runtime

Build once while package registries are available, then the application itself requires no network or API key:

```bash
docker compose build
docker compose up --pull never
```

Open `http://localhost:8000`. The single image serves the compiled React app and API; SQLite persists in the `originguard-data` volume. The host used to build this portfolio has no Docker, so GitHub Actions is configured to validate container build, health, and offline `--pull never` startup on the first push.

## Seeded demo and KPIs

Create a fresh governed demo database and record all four scenarios:

```bash
python scripts/run_seeded_demo.py --database var/seeded-demo.db
```

The command refuses to overwrite governed data. Its JSON output reports:

- evidence-completeness rate;
- average decision cycle time;
- percentage auto-cleared;
- percentage escalated;
- percentage held.

The same current-state metrics are available at `GET /api/kpis`. With the fixed demo clock, the expected recorded mix is 50% auto-cleared, 25% escalated, and 25% held; three of four scenarios have complete evidence (75%).

## Tests

```bash
pytest
cd frontend
npm test
npm run build
```

CI runs these checks on Python 3.12 and Node 22, then builds the Docker image, starts Compose with `--pull never`, waits for health, and calls `/api/health`.

## Screenshots

1. [Clean release review](screenshots/01-clean-release.png)
2. [Fictional match and hold](screenshots/02-fictional-match-hold.png)
3. [Incomplete evidence escalation](screenshots/03-incomplete-evidence.png)
4. [Heightened sector documentation](screenshots/04-heightened-sector.png)
5. [Recorded clean release](screenshots/05-recorded-release.png)
6. [Recorded hold and audit trail](screenshots/06-recorded-hold-audit.png)
7. [Mobile inbound queue](screenshots/07-mobile-queue.png)
8. [Mobile consequential approval](screenshots/08-mobile-approval.png)

## Repository map

- `src/originguard/policy.py` — deterministic screening, evidence, sector, and disposition policy.
- `src/originguard/workflow.py` — bounded pre-write orchestration.
- `src/originguard/repository.py` — approvals, immutable recording, audit, concurrency, and KPIs.
- `src/originguard/api.py` — FastAPI contract and compiled-UI serving.
- `frontend/` — React/TypeScript review console.
- `tests/` — deterministic, adversarial governance, API, and scenario coverage.
- `docs/interview-talking-points.md` — concise architecture and portfolio discussion guide.

## Limitations

This is intentionally synthetic and non-commercial. It has no authentication provider, authorization service, production key management, real watchlist ingestion, document OCR, live PO feed, legal-rule update process, Postgres implementation, production observability, or disaster-recovery system. Approval tokens are suitable for demonstrating binding and replay controls, not for replacing enterprise identity or digital signatures.
