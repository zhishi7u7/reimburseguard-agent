import {render, screen} from "@testing-library/react";
import {RiskPanel} from "./RiskPanel";
import type {DocumentRecord} from "../types";

const baseDocument = {
  id: "doc-risk",
  filename: "hotel.png",
  created_at: "2026-12-10T10:00:00",
  status: "needs_review",
  ocr_text: "",
  fields: {
    document_type: "发票",
    seller_name: "杭城悦庭酒店管理有限公司",
    invoice_code: "",
    invoice_number: "HTL001",
    issue_date: "2026-12-10",
    buyer_name: "杭州澄川智能科技有限公司",
    buyer_tax_id: "91330100MA7ZP0000Q",
    subtotal_amount: 1415.09,
    tax_amount: 84.91,
    total_amount: 1500,
    category: "差旅住宿",
    currency: "CNY",
    payment_method: "个人微信",
    line_items: [],
    confidence: 0.9,
    notes: []
  },
  validation: {valid: true, errors: [], warnings: []},
  duplicate_of: null,
  extraction_source: "rules",
  field_confidence: {},
  field_sources: {},
  low_confidence_fields: [],
  matched_transaction_id: null,
  match_result: {},
  policy_status: "blocked",
  policy_result: {status: "blocked", blockers: ["人工将总金额从 109 调高到 1809"], warnings: [], explanations: []},
  processing_stage: "blocked",
  source_channel: "upload",
  system_notices: [],
  reimbursement_mode: "personal",
  reimbursement_mode_source: "manual",
  reimbursement_info: {reimburser_name: "", payee_account: "", payee_bank: ""},
  risk_score: 88,
  risk_result: {
    risk_score: 88,
    risk_level: "high",
    threshold: 70,
    requires_review: true,
    evaluated_at: "2026-12-20",
    policy_id: "policy-default-v1",
    policy_version: "1.0.0",
    checks: [
      {
        key: "human_edit_amount_raised",
        title: "人工改值：金额调高",
        status: "triggered",
        severity: "high",
        weight: 75,
        score: 75,
        blocking: false,
        message: "人工将总金额从 109.0 调高到 1809.0，需复核并留痕",
        evidence: [
          {field: "total_amount", value: 1809, compared_to: 109, expected: "与 AI 抽取快照一致", rule_key: "human_edit_amount_raised"}
        ]
      },
      {
        key: "duplicate_invoice_number",
        title: "发票号重复",
        status: "triggered",
        severity: "high",
        weight: 85,
        score: 85,
        blocking: true,
        message: "疑似重复报销：规范化发票号码与历史单据完全一致",
        evidence: [
          {field: "invoice_number", value: "INV-1", compared_to: "INV-1", rule_key: "duplicate_invoice_number", document_id: "hist-1"}
        ]
      }
    ],
    triggered_checks: []
  },
  human_edits: [
    {
      field: "total_amount",
      label: "总金额",
      before: 109,
      after: 1809,
      delta: 1700,
      change_type: "amount_increased",
      risk_level: "high"
    }
  ]
} as unknown as DocumentRecord;

test("renders risk score ring, triggered checks with evidence and diff highlighting", () => {
  const {container} = render(<RiskPanel document={baseDocument} />);
  expect(screen.getByRole("heading", {name: "风控面板"})).toBeInTheDocument();
  expect(screen.getByRole("img", {name: "风险分 88 分，高风险"})).toBeInTheDocument();
  expect(container.querySelector(".risk-summary")).toHaveTextContent("命中 2 项风险检查");
  expect(screen.getByText("人工改值：金额调高")).toBeInTheDocument();
  expect(screen.getByText("疑似重复报销：规范化发票号码与历史单据完全一致")).toBeInTheDocument();
  expect(screen.getAllByText("human_edit_amount_raised").length).toBeGreaterThan(0);
  expect(screen.getByText(/与 AI 抽取快照一致/)).toBeInTheDocument();
  expect(screen.getByText(/hist-1/)).toBeInTheDocument();
  expect(screen.getByText(/\+1700\.00/)).toBeInTheDocument();
  expect(container.querySelector(".edit-diff-high")).not.toBeNull();
  expect(container.querySelector(".risk-ring-value")).not.toBeNull();
});

test("renders a waiting state before risk evaluation exists", () => {
  const document = {...baseDocument, risk_result: {}, risk_score: 0, human_edits: []} as DocumentRecord;
  render(<RiskPanel document={document} />);
  expect(screen.getByText("尚未生成风险画像")).toBeInTheDocument();
  expect(screen.queryByRole("img", {name: /风险分/})).not.toBeInTheDocument();
});

test("shows all-clear message when risk exists but nothing triggered", () => {
  const document = {
    ...baseDocument,
    risk_score: 0,
    human_edits: [],
    risk_result: {
      risk_score: 0,
      risk_level: "low",
      threshold: 70,
      checks: [{key: "legal_amount", title: "金额合法性", status: "passed", severity: "high", weight: 65, score: 0, blocking: false, message: "报销金额大于 0", evidence: []}],
      triggered_checks: [],
      evaluated_at: "2026-12-20"
    }
  } as DocumentRecord;
  render(<RiskPanel document={document} />);
  expect(screen.getByRole("img", {name: "风险分 0 分，低风险"})).toBeInTheDocument();
  expect(screen.getByText(/未命中风险检查项/)).toBeInTheDocument();
  expect(screen.getByText(/未检测到人工改值/)).toBeInTheDocument();
});
