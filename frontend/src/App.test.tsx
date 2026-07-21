import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { api } from "./api";

vi.mock("./api", () => ({ api: {
  queue: vi.fn(), detail: vi.fn(), audit: vi.fn(), approve: vi.fn(), record: vi.fn(),
} }));

const shipment = { id: "SHP-FLAGGED-001", po_number: "PO-1002", supplier_id: "SUP-FLAGGED", scenario: "fictional_watchlist_hold", sector: "textiles", expected_disposition: "hold" as const, expected_heightened_docs: false };
const decision = { disposition: "hold" as const, rationale_codes: ["FICTIONAL_WATCHLIST_HOLD"], rationale: "A fictional hold-severity rule matched the disclosed origin chain.", heightened_documentation: false, flagged: true };
const completeness = { complete: true, required_documents: ["commercial_invoice"], present_documents: ["commercial_invoice"], missing_documents: [], invalid_document_ids: [], invalid_origin_node_ids: [] };
const queueItem = { shipment, decision, completeness, match_count: 1, sector_flag_count: 0, version: 0, latest_record: null };
const detail = { ...queueItem, chain: [{ id: "ORG-1", tier: 1, entity_name: "Fictional Red Mesa Fibers Ltd.", region_code: "XZ-NORTH", material: "fiber" }], documents: [{ id: "DOC-1", kind: "commercial_invoice", filename: "invoice.txt", sha256: "a".repeat(64) }], facts: [], matches: [{ rule_id: "FW-1", match_type: "entity", matched_value: "Fictional Red Mesa Fibers Ltd.", severity: "hold", rationale: "Synthetic match." }], sector_flags: [], packet: { packet_hash: "b".repeat(64) }, approval_required: true };

describe("governed decision interaction", () => {
  beforeEach(() => {
    vi.mocked(api.queue).mockResolvedValue([queueItem]);
    vi.mocked(api.detail).mockResolvedValue(detail);
    vi.mocked(api.audit).mockResolvedValue([]);
    vi.mocked(api.approve).mockResolvedValue({ token: "one-use-token" });
    vi.mocked(api.record).mockResolvedValue({});
  });

  it("requires an approver before recording a consequential hold", async () => {
    const user = userEvent.setup();
    render(<App />);
    const action = await screen.findByRole("button", { name: /approve & record hold/i });
    expect(action).toBeDisabled();
    await user.type(screen.getByLabelText(/human approver id/i), "reviewer@example.test");
    expect(action).toBeEnabled();
    await user.click(action);
    await waitFor(() => expect(api.approve).toHaveBeenCalledWith("SHP-FLAGGED-001", "reviewer@example.test"));
    expect(api.record).toHaveBeenCalledWith("SHP-FLAGGED-001", 0, "one-use-token");
    expect(await screen.findByRole("status")).toHaveTextContent(/immutable evidence packet/i);
  });
});
