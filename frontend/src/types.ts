export type ExpenseFields = {
  document_type: string;
  seller_name: string;
  invoice_code: string;
  invoice_number: string;
  issue_date: string;
  buyer_name: string;
  buyer_tax_id: string;
  subtotal_amount: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  category: string;
  payment_method: string;
  line_items: Array<{name: string; amount?: number | null; quantity?: unknown}>;
  confidence: number;
  notes: string[];
};

export type ReimbursementMode = "unset" | "corporate" | "personal";

export type ReimbursementInfo = {
  reimburser_name: string;
  payee_account: string;
  payee_bank: string;
};

export type DocumentRecord = {
  id: string;
  filename: string;
  created_at: string;
  status: string;
  ocr_text: string;
  fields: ExpenseFields;
  validation: {valid: boolean; errors: string[]; warnings: string[]};
  duplicate_of: string | null;
  extraction_source: string;
  field_confidence: Record<string, number>;
  field_sources: Record<string, string>;
  low_confidence_fields: string[];
  matched_transaction_id: string | null;
  match_result: {matched?: boolean; score?: number; reasons?: string[]; transaction?: TransactionRecord};
  policy_status: string;
  policy_result: {status?: string; blockers?: string[]; warnings?: string[]; explanations?: string[]};
  processing_stage: string;
  source_channel: string;
  system_notices: Array<{level: string; source: string; message: string; technical_detail: string}>;
  reimbursement_mode: ReimbursementMode;
  reimbursement_mode_source: "auto" | "manual";
  reimbursement_info: ReimbursementInfo;
};

export type Dashboard = {
  total_documents: number;
  automation_rate: number;
  agent_handled_count?: number;
  agent_success_count?: number;
  agent_success_rate?: number | null;
  blocked_count: number;
  needs_review_count: number;
  auto_ready_count: number;
  estimated_minutes_saved: number;
  funnel: Record<string, number>;
  category_spend: Record<string, number>;
};

export type TransactionRecord = {
  id: string;
  merchant: string;
  transaction_date: string;
  amount: number;
  category: string;
  cardholder: string;
  memo: string;
  status: string;
};

export type AgentRun = {
  id: string;
  status: string;
  goal: string;
  risk_level: string;
  observations: string[];
  public_rationale: string;
  confirmed_at?: string | null;
  human_confirmation_required: boolean;
  steps: AgentStep[];
};

export type AgentStep = {
  id: string;
  tool_name: string;
  status: string;
  error: string;
  output: Record<string, unknown>;
  requires_confirmation: boolean;
};

export type AutomationRun = {
  id: string;
  started_at: string;
  completed_at: string;
  success: number;
  log: string;
  screenshot_path: string;
};

export type AuditEvent = {
  id: string;
  document_id?: string;
  created_at: string;
  event_type: string;
  title: string;
  detail: Record<string, unknown>;
};

export type RecentAuditEvent = AuditEvent & {
  document_id: string;
  document_filename: string;
  agent_sentence: string;
};

export type AgentConfig = {
  enabled: boolean;
  config: {model: string; thinking: string; reasoning_effort: string};
  agent_enabled?: boolean;
  agent_config?: {model: string; thinking: string; reasoning_effort: string};
};

export type SseEvent = {
  type: string;
  [key: string]: unknown;
};
