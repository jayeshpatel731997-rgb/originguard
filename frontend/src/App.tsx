import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { AuditEvent, Detail, Disposition, QueueItem } from "./types";
import "./styles.css";

const dispositionLabel: Record<Disposition, string> = {
  release: "Release", hold: "Hold", escalate: "Escalate",
};

function Badge({ disposition }: { disposition: Disposition }) {
  return <span className={`badge badge--${disposition}`}>{dispositionLabel[disposition]}</span>;
}

function QueueCard({ item, active, onSelect }: { item: QueueItem; active: boolean; onSelect: () => void }) {
  return (
    <button className={`queue-card ${active ? "queue-card--active" : ""}`} onClick={onSelect} aria-pressed={active}>
      <span className="queue-card__top"><strong>{item.shipment.po_number}</strong><Badge disposition={item.decision.disposition} /></span>
      <span>{item.shipment.supplier_id.replace("SUP-", "Fictional supplier · ")}</span>
      <span className="queue-card__meta">
        {item.completeness.complete ? "Evidence complete" : `${item.completeness.missing_documents.length} documents missing`}
        {item.latest_record ? " · Recorded" : " · Awaiting action"}
      </span>
    </button>
  );
}

function EmptyState({ children }: { children: string }) {
  return <div className="empty-state">{children}</div>;
}

export default function App() {
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | undefined>(() =>
    new URLSearchParams(window.location.search).get("shipment") ?? undefined
  );
  const [detail, setDetail] = useState<Detail>();
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [approver, setApprover] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [notice, setNotice] = useState<string>();

  const refreshQueue = async () => {
    const items = await api.queue();
    setQueue(items);
    setSelectedId((current) => current ?? items[0]?.shipment.id);
  };

  useEffect(() => { refreshQueue().catch((reason: Error) => setError(reason.message)); }, []);
  useEffect(() => {
    if (!selectedId) return;
    setDetail(undefined); setError(undefined);
    Promise.all([api.detail(selectedId), api.audit(selectedId)])
      .then(([nextDetail, nextAudit]) => { setDetail(nextDetail); setAudit(nextAudit); })
      .catch((reason: Error) => setError(reason.message));
  }, [selectedId]);

  const missing = useMemo(() => detail?.completeness.missing_documents ?? [], [detail]);

  async function recordDecision() {
    if (!detail) return;
    setBusy(true); setError(undefined); setNotice(undefined);
    try {
      let token: string | undefined;
      if (detail.approval_required) {
        if (!approver.trim()) throw new Error("Enter an attributable human approver ID.");
        token = (await api.approve(detail.shipment.id, approver)).token;
      }
      await api.record(detail.shipment.id, detail.version, token);
      setNotice(`${dispositionLabel[detail.decision.disposition]} recorded with immutable evidence packet.`);
      setApprover("");
      await refreshQueue();
      setDetail(await api.detail(detail.shipment.id));
      setAudit(await api.audit(detail.shipment.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to record decision");
    } finally { setBusy(false); }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><span className="brand__mark" aria-hidden="true">OG</span><div><strong>OriginGuard</strong><span>Pre-import evidence console</span></div></div>
        <div className="prototype-pill">Synthetic prototype</div>
      </header>
      <div className="legal-banner" role="note">FICTIONAL watchlists and synthetic data only · Learning/demo use · Not legal or customs advice</div>
      <main className="workspace">
        <aside className="queue" aria-label="Inbound shipment queue">
          <div className="section-heading"><div><p className="eyebrow">Inbound review</p><h1>Shipment queue</h1></div><span className="count">{queue.length}</span></div>
          <div className="queue-list">
            {queue.length ? queue.map((item) => <QueueCard key={item.shipment.id} item={item} active={selectedId === item.shipment.id} onSelect={() => setSelectedId(item.shipment.id)} />) : <EmptyState>No inbound shipments.</EmptyState>}
          </div>
        </aside>
        <section className="case" aria-live="polite">
          {error && <div className="alert alert--error" role="alert">{error}</div>}
          {notice && <div className="alert alert--success" role="status">{notice}</div>}
          {!detail && !error ? <div className="loading">Loading evidence workspace…</div> : detail && <>
            <div className="case-header">
              <div><p className="eyebrow">{detail.shipment.id}</p><h2>{detail.shipment.po_number}</h2><p>{detail.shipment.sector.replaceAll("_", " ")} · version {detail.version}</p></div>
              <Badge disposition={detail.decision.disposition} />
            </div>
            <div className="metrics" aria-label="Case summary">
              <div><span>Evidence</span><strong>{detail.completeness.present_documents.length}/{detail.completeness.required_documents.length}</strong></div>
              <div><span>Fictional matches</span><strong>{detail.matches.length}</strong></div>
              <div><span>Origin tiers</span><strong>{Math.max(...detail.chain.map((node) => node.tier))}</strong></div>
              <div><span>Packet</span><strong className="hash">{detail.packet.packet_hash.slice(0, 10)}…</strong></div>
            </div>
            <section className="panel decision-panel">
              <div><p className="eyebrow">Deterministic policy recommendation</p><h3>{dispositionLabel[detail.decision.disposition]} shipment</h3><p>{detail.decision.rationale}</p></div>
              {detail.latest_record ? <div className="recorded-state">Decision recorded at version {detail.version}</div> : <div className="action-box">
                {detail.approval_required && <label>Human approver ID<input value={approver} onChange={(event) => setApprover(event.target.value)} placeholder="name@example.test" autoComplete="off" /></label>}
                <button className="primary-action" disabled={busy || (detail.approval_required && !approver.trim())} onClick={recordDecision}>{busy ? "Recording…" : `${detail.approval_required ? "Approve & record" : "Record"} ${detail.decision.disposition}`}</button>
                <small>{detail.approval_required ? "A one-use token will bind this approver to the packet and decision." : "Clean releases are recorded without a consequential approval gate."}</small>
              </div>}
            </section>
            <div className="two-column">
              <section className="panel"><p className="eyebrow">Evidence packet</p><h3>Document completeness</h3>{missing.length ? <ul className="missing-list">{missing.map((item) => <li key={item}>{item.replaceAll("_", " ")}</li>)}</ul> : <p className="complete-line">All required evidence is present and integrity-checked.</p>}<div className="document-list">{detail.documents.map((document) => <div key={document.id}><span>{document.kind.replaceAll("_", " ")}</span><code>{document.sha256.slice(0, 12)}…</code></div>)}</div></section>
              <section className="panel"><p className="eyebrow">Screening result</p><h3>{detail.matches.length ? "Fictional rule matches" : "No fictional matches"}</h3>{detail.matches.length ? detail.matches.map((match) => <div className="match" key={match.rule_id}><strong>{match.matched_value}</strong><span>{match.match_type} · {match.severity}</span><p>{match.rationale}</p></div>) : <EmptyState>The disclosed chain did not match any bundled fictional rule.</EmptyState>}</section>
            </div>
            <section className="panel"><p className="eyebrow">Traceability</p><h3>Component-origin chain</h3><div className="chain">{detail.chain.map((node) => <div className="chain-node" key={node.id}><span>Tier {node.tier}</span><strong>{node.entity_name}</strong><small>{node.material} · {node.region_code}</small></div>)}</div></section>
            <section className="panel"><p className="eyebrow">Append-only history</p><h3>Audit trail</h3>{audit.length ? <ol className="audit-list">{audit.map((event) => <li key={event.sequence}><span>{event.event_type.replaceAll("_", " ")}</span><strong>{event.actor_id}</strong><time>{new Date(event.occurred_at).toLocaleString()}</time></li>)}</ol> : <EmptyState>No governed actions recorded yet.</EmptyState>}</section>
          </>}
        </section>
      </main>
    </div>
  );
}
