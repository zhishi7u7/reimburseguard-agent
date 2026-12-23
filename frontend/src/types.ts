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
  currency?: string;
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

export type RiskEvidence = {
  field: string;
  value: unknown;
  compared_to: unknown;
  expected?: unknown;
  rule_key: string;
  document_id?: string;
};

export type RiskCheck = {
  key: string;
  title: string;
  status: "triggered" | "passed";
  severity: "high" | "medium" | "low" | "info" | string;
  weight: number;
  score: number;
  blocking: boolean;
  message: string;
  evidence: RiskEvidence[];
};

export type HumanEdit = {
  field: string;
  label: string;
  before: unknown;
  after: unknown;
  delta?: number | null;
  change_type: string;
  risk_level: "high" | "medium" | "low" | string;
};

export type RiskResult = {
  risk_score?: number;
  score?: number;
  risk_level?: "low" | "medium" | "high" | string;
  threshold?: number;
  requires_review?: boolean;
  checks?: RiskCheck[];
  triggered_checks?: RiskCheck[];
  flags?: Record<string, boolean | string | null>;
  duplicate_of?: string | null;
  human_edits?: HumanEdit[];
  blocking_findings?: RiskCheck[];
  evaluated_at?: string;
  policy_id?: string | null;
  policy_version?: string | null;
};

export type MatchedRule = {
  rule_id: string;
  rule_key: string;
  type?: string;
  effect: "block" | "warn" | "require_approval" | string;
  clause_ref: string;
  detail: string;
  priority?: number;
  specificity?: number;
  waived?: boolean;
  waived_reason?: string;
};

export type PolicyResult = {
  status?: string;
  blockers?: string[];
  warnings?: string[];
  explanations?: string[];
  matched_rules?: MatchedRule[];
  required_approvals?: string[];
  requires_approval?: boolean;
  policy_id?: string | null;
  policy_version?: string | null;
  policy_name?: string | null;
  evaluated_at?: string;
  risk_result?: RiskResult;
  risk_score?: number;
  risk_level?: string;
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
  policy_result: PolicyResult;
  processing_stage: string;
  source_channel: string;
  system_notices: Array<{level: string; source: string; message: string; technical_detail: string}>;
  reimbursement_mode: ReimbursementMode;
  reimbursement_mode_source: "auto" | "manual";
  reimbursement_info: ReimbursementInfo;
  ai_fields_snapshot?: Partial<ExpenseFields>;
  human_edits?: HumanEdit[];
  risk_result?: RiskResult;
  risk_score?: number;
  policy_evaluation_id?: string | null;
  employee_id?: string;
  employee_grade?: string;
  city_tier?: number | null;
  evaluation_date?: string | null;
  nights?: number | null;
  days?: number | null;
  person_count?: number | null;
  total_reimbursement_amount?: number | null;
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
  risk_distribution?: {low: number; medium: number; high: number};
  risk_intercepted_count?: number;
  risk_triggered_checks?: Array<{key: string; title: string; count: number}>;
  policy_clause_hits?: Array<{clause_ref: string; count: number}>;
};

export type PolicyRule = {
  id: string;
  policy_id?: string;
  rule_key: string;
  type: string;
  scope: Record<string, unknown>;
  condition: Record<string, unknown>;
  effect: "block" | "warn" | "require_approval" | string;
  message_template: string;
  clause_ref: string;
  priority: number;
  enabled: boolean;
};

export type PolicyRecord = {
  id: string;
  name: string;
  version: string;
  status: "draft" | "active" | "archived" | string;
  effective_from: string | null;
  effective_to: string | null;
  source_doc: string;
  notes: string;
  created_at: string;
  rules: PolicyRule[];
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
