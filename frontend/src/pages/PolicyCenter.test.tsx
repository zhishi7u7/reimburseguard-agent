import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {MemoryRouter} from "react-router-dom";
import {PolicyCenter} from "./PolicyCenter";
import {ToastProvider} from "../components/ToastProvider";
import {api} from "../lib/apiClient";

const policies = [
  {
    id: "policy-default-v1",
    name: "ReimburseGuard 默认费用报销政策",
    version: "1.0.0",
    status: "active",
    effective_from: "2026-01-01",
    effective_to: "2027-12-31",
    source_doc: "policies/default_policy.yaml",
    notes: "默认演示政策",
    created_at: "2026-12-01T10:00:00",
    rules: [
      {
        id: "rule-1",
        policy_id: "policy-default-v1",
        rule_key: "single_amount_limit",
        type: "amount_limit",
        scope: {},
        condition: {limit: 2000, per: "transaction"},
        effect: "block",
        message_template: "单笔金额超过 {limit:.2f} 元",
        clause_ref: "第 3.2 条 单笔报销超过 2000 元需专项审批",
        priority: 100,
        enabled: true
      },
      {
        id: "rule-2",
        policy_id: "policy-default-v1",
        rule_key: "meal_category_threshold",
        type: "category_threshold",
        scope: {category: "餐饮"},
        condition: {threshold: 300},
        effect: "warn",
        message_template: "{category} 类金额超过建议阈值 {threshold:.2f} 元",
        clause_ref: "第 5.3 条 餐饮报销超过 300 元需补充事由",
        priority: 80,
        enabled: true
      }
    ]
  },
  {
    id: "policy-draft-v2",
    name: "差旅专项政策",
    version: "2.0.0",
    status: "draft",
    effective_from: "2026-01-01",
    effective_to: "2027-12-31",
    source_doc: "policy-center",
    notes: "草稿",
    created_at: "2026-12-02T10:00:00",
    rules: []
  }
];

const documents = [
  {
    id: "doc-hotel",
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
      subtotal_amount: 849.06,
      tax_amount: 50.94,
      total_amount: 900,
      category: "差旅住宿",
      currency: "CNY",
      payment_method: "企业卡",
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
    policy_status: "warning",
    policy_result: {},
    processing_stage: "needs_human_review",
    source_channel: "upload",
    system_notices: [],
    reimbursement_mode: "personal",
    reimbursement_mode_source: "manual",
    reimbursement_info: {reimburser_name: "", payee_account: "", payee_bank: ""},
    employee_grade: "P6",
    city_tier: 1,
    evaluation_date: "2026-12-20",
    nights: 1
  }
];

vi.mock("../lib/apiClient", () => ({
  api: {
    policies: vi.fn(async () => policies),
    documents: vi.fn(async () => documents),
    updatePolicyRule: vi.fn(async (policyId: string, ruleId: string, payload: Record<string, unknown>) => ({...policies[0].rules[0], id: ruleId, ...payload})),
    addPolicyRule: vi.fn(async () => policies[0].rules[0]),
    deletePolicyRule: vi.fn(async () => ({deleted: "rule-1"})),
    activatePolicy: vi.fn(async (id: string) => ({...policies[1], id, status: "active"})),
    archivePolicy: vi.fn(async () => ({...policies[1], status: "archived"})),
    createPolicy: vi.fn(async () => policies[1]),
    simulatePolicy: vi.fn(async () => ({
      status: "blocked",
      policy_id: "policy-default-v1",
      policy_version: "1.0.0",
      policy_name: "ReimburseGuard 默认费用报销政策",
      blockers: ["一线城市 P5-P6 住宿超过 600.00 元/晚（实际 900.00 元/晚）"],
      warnings: [],
      risk_score: 0,
      requires_approval: false,
      matched_rules: [
        {
          rule_id: "rule-lodging",
          rule_key: "lodging_first_tier_p5_p6",
          type: "amount_limit",
          effect: "block",
          clause_ref: "第 4.1 条 一线城市住宿标准 600 元/晚",
          detail: "一线城市 P5-P6 住宿超过 600.00 元/晚（实际 900.00 元/晚）",
          priority: 96
        }
      ]
    }))
  }
}));

function renderPolicyCenter() {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter>
          <PolicyCenter />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

test("renders policy versions, rules and clause references", async () => {
  renderPolicyCenter();

  expect(await screen.findByRole("heading", {name: "政策中心"})).toBeInTheDocument();
  expect(await screen.findByRole("heading", {name: "ReimburseGuard 默认费用报销政策"})).toBeInTheDocument();
  expect(screen.getByText("差旅专项政策")).toBeInTheDocument();
  expect(screen.getByText("single_amount_limit")).toBeInTheDocument();
  expect(screen.getByText("第 3.2 条 单笔报销超过 2000 元需专项审批")).toBeInTheDocument();
  expect(screen.getByText("当前生效版本。规则修改保存后立即参与政策评估与审计留痕。")).toBeInTheDocument();
});

test("selects a ticket and simulates rules without persisting", async () => {
  const user = userEvent.setup();
  renderPolicyCenter();

  const select = await screen.findByLabelText("选择票据");
  await user.selectOptions(select, "doc-hotel");
  expect(screen.getByLabelText("职级 grade")).toHaveValue("P6");
  expect(screen.getByLabelText("城市等级 city_tier")).toHaveValue("1");
  await user.click(screen.getByRole("button", {name: /开始试算/}));

  await waitFor(() => expect(api.simulatePolicy).toHaveBeenCalledTimes(1));
  const payload = vi.mocked(api.simulatePolicy).mock.calls[0][0] as Record<string, unknown>;
  expect(payload.policy_id).toBe("policy-default-v1");
  expect((payload.fields as Record<string, unknown>).total_amount).toBe(900);
  expect((payload.context as Record<string, unknown>).grade).toBe("P6");
  expect((payload.context as Record<string, unknown>).city_tier).toBe(1);

  expect(await screen.findByText("命中 1 条规则")).toBeInTheDocument();
  expect(screen.getByText("第 4.1 条 一线城市住宿标准 600 元/晚")).toBeInTheDocument();
  expect(screen.getByText("lodging_first_tier_p5_p6")).toBeInTheDocument();
  expect(screen.queryByText(/已写入/)).not.toBeInTheDocument();
});

test("toggles a rule and edits JSON scope/condition through the rule dialog", async () => {
  const user = userEvent.setup();
  renderPolicyCenter();
  await screen.findByText("single_amount_limit");
  const checkbox = screen.getAllByRole("checkbox")[0];
  await user.click(checkbox);
  await waitFor(() => expect(api.updatePolicyRule).toHaveBeenCalledWith("policy-default-v1", "rule-1", {enabled: false}));

  const secondRule = screen.getByText("meal_category_threshold").closest("article");
  expect(secondRule).not.toBeNull();
  await user.click(within(secondRule as HTMLElement).getByRole("button", {name: /编辑/}));
  const dialog = await screen.findByRole("dialog", {name: "编辑规则"});
  const condition = within(dialog).getByLabelText("条件 condition（JSON）");
  fireEvent.change(condition, {target: {value: '{"threshold": 260}'}});
  await user.click(within(dialog).getByRole("button", {name: /保存规则/}));
  await waitFor(() => {
    expect(api.updatePolicyRule).toHaveBeenCalledWith(
      "policy-default-v1",
      "rule-2",
      expect.objectContaining({
        rule_key: "meal_category_threshold",
        condition: {threshold: 260},
        scope: {category: "餐饮"}
      })
    );
  });
});
