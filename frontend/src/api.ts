import type { AuditEvent, Detail, QueueItem } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  queue: () => request<QueueItem[]>("/api/shipments"),
  detail: (id: string) => request<Detail>(`/api/shipments/${id}`),
  audit: (id: string) => request<AuditEvent[]>(`/api/audit?shipment_id=${encodeURIComponent(id)}`),
  approve: (id: string, approverId: string) => request<{ token: string }>(`/api/shipments/${id}/approval`, {
    method: "POST", body: JSON.stringify({ approver_id: approverId }),
  }),
  record: (id: string, version: number, token?: string) => request(`/api/shipments/${id}/decision`, {
    method: "POST",
    body: JSON.stringify({
      expected_version: version,
      idempotency_key: `ui-${id}-${version}`,
      approval_token: token ?? null,
    }),
  }),
};
