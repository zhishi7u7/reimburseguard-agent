import type {
  AgentConfig,
  AgentRun,
  AuditEvent,
  AutomationRun,
  Dashboard,
  DocumentRecord,
  PolicyRecord,
  PolicyRule,
  PolicyResult,
  RecentAuditEvent,
  TransactionRecord
} from "../types";

export class ApiError extends Error {
  status: number;
  body: string;

  constructor(status: number, body: string) {
    super(body || `HTTP ${status}`);
    this.status = status;
    this.body = body;
  }
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    throw new ApiError(response.status, await response.text());
  }
  return response.json() as Promise<T>;
}

export async function apiGet<T>(url: string): Promise<T> {
  return readJson<T>(await fetch(url));
}

export async function apiPost<T>(url: string, body?: BodyInit, headers?: HeadersInit): Promise<T> {
  return readJson<T>(await fetch(url, {method: "POST", body, headers}));
}

export async function apiPatch<T>(url: string, payload: unknown): Promise<T> {
  return readJson<T>(
    await fetch(url, {
      method: "PATCH",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    })
  );
}

export async function apiPut<T>(url: string, payload: unknown): Promise<T> {
  return readJson<T>(
    await fetch(url, {
      method: "PUT",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    })
  );
}

export async function apiDelete<T>(url: string): Promise<T> {
  return readJson<T>(await fetch(url, {method: "DELETE"}));
}

type UploadProgressCallback = (progress: number) => void;

function uploadForm<T>(url: string, form: FormData, onProgress?: UploadProgressCallback): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable) return;
      onProgress?.(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(new ApiError(xhr.status, xhr.responseText));
        return;
      }
      try {
        resolve(JSON.parse(xhr.responseText) as T);
      } catch (error) {
        reject(error);
      }
    };
    xhr.onerror = () => reject(new ApiError(xhr.status || 0, "上传请求失败"));
    xhr.send(form);
  });
}

export const api = {
  dashboard: () => apiGet<Dashboard>("/api/dashboard"),
  recentAudit: () => apiGet<RecentAuditEvent[]>("/api/audit/recent"),
  documents: () => apiGet<DocumentRecord[]>("/api/documents"),
  document: (id: string) => apiGet<DocumentRecord>(`/api/documents/${id}`),
  transactions: () => apiGet<TransactionRecord[]>("/api/transactions"),
  seedTransactions: () => apiPost<TransactionRecord[]>("/api/transactions/seed"),
  inboxIntake: () => apiPost<{documents: DocumentRecord[]}>("/api/intake/inbox"),
  resetDemo: () => apiPost<{deleted: Record<string, number>; message: string}>("/api/demo/reset"),
  uploadDocument: (file: File, onProgress?: UploadProgressCallback) => {
    const form = new FormData();
    form.append("file", file);
    return uploadForm<DocumentRecord>("/api/documents", form, onProgress);
  },
  uploadBatch: (files: File[], onProgress?: UploadProgressCallback) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    return uploadForm<{documents: DocumentRecord[]}>("/api/documents/batch", form, onProgress);
  },
  updateDocument: (id: string, fields: unknown) => apiPatch<DocumentRecord>(`/api/documents/${id}`, {fields}),
  setReimbursement: (id: string, payload: unknown) =>
    apiPost<DocumentRecord>(`/api/documents/${id}/reimbursement`, JSON.stringify(payload), {
      "Content-Type": "application/json"
    }),
  match: (id: string) => apiPost<DocumentRecord["match_result"]>(`/api/documents/${id}/match`),
  policyCheck: (id: string) => apiPost<DocumentRecord["policy_result"]>(`/api/documents/${id}/policy-check`),
  confirmNotDuplicate: (id: string) => apiPost<DocumentRecord>(`/api/documents/${id}/confirm-not-duplicate`),
  escalatePolicy: (id: string) => apiPost<DocumentRecord>(`/api/documents/${id}/escalate-policy`),
  policyException: (id: string, reason: string) =>
    apiPost<DocumentRecord>(`/api/documents/${id}/policy-exception`, JSON.stringify({reason}), {
      "Content-Type": "application/json"
    }),
  abandonReview: (id: string) => apiPost<DocumentRecord>(`/api/documents/${id}/abandon-review`),
  agentRuns: (id: string) => apiGet<AgentRun[]>(`/api/documents/${id}/agent-runs`),
  agentConfirm: (id: string, runId: string) =>
    apiPost<{success: boolean; log: string[]}>(`/api/documents/${id}/agent-confirm`, JSON.stringify({run_id: runId}), {
      "Content-Type": "application/json"
    }),
  agentReject: (id: string, runId: string, reason: string) =>
    apiPost<{run_id: string; status: string; reason: string}>(
      `/api/documents/${id}/agent-reject`,
      JSON.stringify({run_id: runId, reason}),
      {"Content-Type": "application/json"}
    ),
  audit: (id: string) => apiGet<AuditEvent[]>(`/api/documents/${id}/audit`),
  automationRuns: (id: string) => apiGet<AutomationRun[]>(`/api/documents/${id}/automation-runs`),
  actionPlan: (id: string) => apiGet<{steps: string[]}>(`/api/documents/${id}/action-plan`),
  agentConfig: () => apiGet<AgentConfig>("/api/agent/config"),
  policies: () => apiGet<PolicyRecord[]>("/api/policies"),
  createPolicy: (payload: unknown) =>
    apiPost<PolicyRecord>("/api/policies", JSON.stringify(payload), {"Content-Type": "application/json"}),
  updatePolicy: (id: string, payload: unknown) => apiPut<PolicyRecord>(`/api/policies/${id}`, payload),
  addPolicyRule: (policyId: string, payload: unknown) =>
    apiPost<PolicyRule>(`/api/policies/${policyId}/rules`, JSON.stringify(payload), {"Content-Type": "application/json"}),
  updatePolicyRule: (policyId: string, ruleId: string, payload: unknown) =>
    apiPut<PolicyRule>(`/api/policies/${policyId}/rules/${ruleId}`, payload),
  deletePolicyRule: (policyId: string, ruleId: string) =>
    apiDelete<{deleted: string}>(`/api/policies/${policyId}/rules/${ruleId}`),
  activatePolicy: (id: string) => apiPost<PolicyRecord>(`/api/policies/${id}/activate`),
  archivePolicy: (id: string) => apiPost<PolicyRecord>(`/api/policies/${id}/archive`),
  simulatePolicy: (payload: unknown) =>
    apiPost<PolicyResult>("/api/policies/simulate", JSON.stringify(payload), {"Content-Type": "application/json"})
};
