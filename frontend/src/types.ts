export type Disposition = "release" | "hold" | "escalate";

export interface Shipment {
  id: string; po_number: string; supplier_id: string; scenario: string; sector: string;
  expected_disposition: Disposition; expected_heightened_docs: boolean;
}
export interface Decision {
  disposition: Disposition; rationale_codes: string[]; rationale: string;
  heightened_documentation: boolean; flagged: boolean;
}
export interface Completeness {
  complete: boolean; required_documents: string[]; present_documents: string[];
  missing_documents: string[]; invalid_document_ids: string[]; invalid_origin_node_ids: string[];
}
export interface QueueItem {
  shipment: Shipment; decision: Decision; completeness: Completeness; match_count: number;
  sector_flag_count: number; version: number; latest_record: null | { disposition: Disposition };
}
export interface Detail extends QueueItem {
  chain: Array<{ id: string; tier: number; entity_name: string; region_code: string; material: string }>;
  documents: Array<{ id: string; kind: string; filename: string; sha256: string }>;
  facts: Array<{ document_id: string; field: string; value: string; extraction_method: string }>;
  matches: Array<{ rule_id: string; match_type: string; matched_value: string; severity: string; rationale: string }>;
  sector_flags: Array<{ rule_id: string; rationale: string }>;
  packet: { packet_hash: string };
  approval_required: boolean;
}
export interface AuditEvent {
  sequence: number; event_type: string; actor_id: string; occurred_at: string;
  payload: Record<string, unknown>;
}
