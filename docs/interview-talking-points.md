# OriginGuard interview talking points

## Thirty-second explanation

OriginGuard is a synthetic pre-import due-diligence prototype. It gathers a tiered component-origin chain, extracts typed facts from attestations, applies deterministic fictional screening and evidence rules, and produces release, hold, or escalate. Consequential decisions require an attributable one-use approval token. The recorded decision always points to an immutable, content-addressed evidence packet and append-only audit trail.

## Architecture choices

- **Deterministic policy, AI extraction only.** The optional AI boundary converts text into typed facts. Those facts are retained for review but never enter the disposition function. This makes the decision path reproducible and unit-testable.
- **Evidence rather than a risk score.** A score can hide assumptions. This prototype exposes the matched fictional rule, missing document, policy rationale, packet hash, approver, and version.
- **Packet before approval.** Approval binds to the exact shipment, disposition, and packet SHA-256. Changing any of them invalidates the token.
- **Defense in depth.** Python enforces workflow invariants; SQLite constraints, transactions, unique keys, and triggers protect the durable state.
- **One orchestrator, bounded tools.** The flow is legible: detect, gather, extract, screen, check, decide, assemble, approve, record, audit.

## Governance cases worth demonstrating

1. A clean shipment records a release without a consequential approval.
2. The fictional Red Mesa entity/region produces a deterministic hold; the API rejects recording without a human approver.
3. The incomplete shipment escalates because origin evidence is absent, even though invoice and packing list exist.
4. The synthetic solar-sector rule adds a bill-of-materials requirement without inventing a fourth disposition.
5. Reusing the same idempotency key with the same request returns the original record; changing the request produces a conflict.
6. A stale shipment version fails, a used approval token fails, and direct database mutation of packets/audit fails.

## National-importance framing

The engineering thesis is that trade-security and forced-labor compliance benefit from proactive, reproducible evidence preparation rather than ad hoc document collection after a shipment is detained. OriginGuard demonstrates technical mechanisms—typed evidence, deterministic policy, approval gates, immutable retention—that can make such workflows more auditable. It is portfolio evidence, not an assertion of legal eligibility; immigration framing belongs with qualified counsel.

## Honest limitations

- All suppliers, regions, rules, and documents are fictional.
- There is no real UFLPA Entity List or sanctioned-party screening.
- SQLite is implemented; Postgres readiness is architectural, not a completed adapter.
- There is no enterprise authentication, signing key, OCR service, production monitoring, or legal-rule maintenance process.
- The system does not determine admissibility and is not legal or customs advice.

## Likely questions

**Why not let the model decide?**

Compliance disposition needs stable precedence, inspectable inputs, and repeatable tests. A model is useful at the unstructured-document boundary, not as the policy engine.

**What makes the packet immutable?**

Canonical JSON is SHA-256 addressed; the decision references that hash. Database triggers reject update/delete on packets and decisions, while audit permits inserts only.

**How do you prevent approval bypass?**

Hold, escalate, and flagged release require a token. The token is stored only as a hash, is bound to shipment/packet/disposition, rejects reserved automated actors, and is consumed transactionally once.

**What would productionization require?**

Enterprise identity and authorization, managed Postgres migrations, secure signing/key management, encrypted object storage, real rule governance with counsel, document malware/OCR controls, observability, backups, recovery tests, and privacy/security review.
