import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {fireEvent, render, screen, waitFor, within} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {MemoryRouter, Route, Routes} from "react-router-dom";
import {Review} from "./Review";
import {ToastProvider} from "../components/ToastProvider";
import {api} from "../lib/apiClient";

const mockApiState = vi.hoisted(() => ({
  automationRuns: [] as Array<Record<string, unknown>>,
  agentRuns: [] as Array<Record<string, unknown>>,
  document: null as Record<string, unknown> | null
}));

const documentFixture = {
  id: "doc-1",
  filename: "invoice.txt",
  created_at: "2026-07-01T10:00:00",
  status: "ready",
  ocr_text: "销售方名称: 上海智造科技有限公司",
  fields: {
    document_type: "发票",
    seller_name: "上海智造科技有限公司",
    invoice_code: "",
    invoice_number: "12345678",
    issue_date: "2026-07-01",
    buyer_name: "杭州澄川智能科技有限公司",
    buyer_tax_id: "91330100MA7ZP0000Q",
    subtotal_amount: 100,
    tax_amount: 9,
    total_amount: 109,
    category: "办公/云服务",
    payment_method: "企业卡",
    line_items: [],
    confidence: 0.86,
    notes: []
  },
  validation: {valid: true, errors: [], warnings: []},
  duplicate_of: null,
  extraction_source: "rules",
  field_confidence: {seller_name: 0.9, total_amount: 0.92},
  field_sources: {},
  low_confidence_fields: [],
  matched_transaction_id: null,
  match_result: {},
  policy_status: "unchecked",
  policy_result: {},
  processing_stage: "extracted",
  source_channel: "upload",
  system_notices: []
};

function streamFrom(chunks: string[]) {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    }
  });
}

vi.mock("../lib/apiClient", () => ({
  api: {
    document: vi.fn(async () => mockApiState.document || documentFixture),
    audit: vi.fn(async () => []),
    automationRuns: vi.fn(async () => mockApiState.automationRuns),
    actionPlan: vi.fn(async () => ({steps: []})),
    agentRuns: vi.fn(async () => mockApiState.agentRuns),
    agentConfig: vi.fn(async () => ({enabled: false, config: {model: "deepseek-v4-pro", thinking: "enabled", reasoning_effort: "max"}})),
    updateDocument: vi.fn(async () => documentFixture),
    setReimbursement: vi.fn(async () => mockApiState.document || documentFixture),
    match: vi.fn(async () => ({})),
    policyCheck: vi.fn(async () => ({})),
    confirmNotDuplicate: vi.fn(async () => documentFixture),
    escalatePolicy: vi.fn(async () => documentFixture),
    policyException: vi.fn(async () => mockApiState.document || documentFixture),
    abandonReview: vi.fn(async () => documentFixture),
    agentConfirm: vi.fn(async () => ({success: false, log: []})),
    agentReject: vi.fn(async () => ({run_id: "", status: "needs_human_review", reason: ""}))
  }
}));

function renderReview(initialEntry: string | {pathname: string; state?: Record<string, unknown>} = "/documents/doc-1") {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route path="/documents/:documentId" element={<Review />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  mockApiState.automationRuns = [];
  mockApiState.agentRuns = [];
  mockApiState.document = null;
  vi.unstubAllGlobals();
});

test("renders the split agent workspace with a one-click run entry", async () => {
  renderReview();

  expect(await screen.findByRole("heading", {name: "智票风控 Agent 工作台"})).toBeInTheDocument();
  expect(screen.getByRole("button", {name: /让 Agent 处理这张票据/})).toBeInTheDocument();
  // 制品面板持久展示，而非分步隐藏
  expect(screen.getByRole("heading", {name: "结构化字段"})).toBeInTheDocument();
  expect(screen.getByRole("heading", {name: "交易匹配"})).toBeInTheDocument();
  expect(screen.getByRole("heading", {name: "政策校验"})).toBeInTheDocument();
  // 相位轨可见
  expect(screen.getByLabelText("Agent 处理相位")).toBeInTheDocument();
});

test("opens automation screenshot evidence in a lightbox", async () => {
  mockApiState.automationRuns = [
    {
      id: "run-1",
      document_id: "doc-1",
      started_at: "2026-07-01T10:05:00",
      completed_at: "2026-07-01T10:05:10",
      success: 1,
      log: "打开报销表单\n提交成功",
      screenshot_path: "D:\\Project\\AI实训\\data\\screenshots\\doc-1.png"
    }
  ];

  renderReview();

  const button = await screen.findByRole("button", {name: /放大自动化截图/});
  fireEvent.click(button);

  expect(await screen.findByRole("dialog", {name: "自动化截图证据"})).toBeInTheDocument();
  expect(screen.getByAltText("自动化截图证据")).toHaveAttribute("src", "/screenshots/doc-1.png");
});

test("renders automation evidence as a structured full-width log card", async () => {
  mockApiState.automationRuns = [
    {
      id: "run-1",
      document_id: "doc-1",
      started_at: "2026-07-01T10:05:00",
      completed_at: "2026-07-01T10:05:10",
      success: 1,
      log: "打开报销表单\n填写字段\n提交成功",
      screenshot_path: "D:\\Project\\AI实训\\data\\screenshots\\doc-1.png"
    }
  ];

  renderReview();

  const evidence = await screen.findByLabelText("执行留痕");
  expect(evidence).toHaveClass("evidence-grid");
  const card = within(evidence).getByLabelText("自动化运行记录");
  expect(card).toHaveClass("automation-log-card");
  expect(within(card).getByText("打开报销表单")).toBeInTheDocument();
  expect(within(card).getByText("填写字段")).toBeInTheDocument();
  expect(within(card).getByText("提交成功")).toBeInTheDocument();
});

test("shows a prominent human review card for receipts that need review", async () => {
  mockApiState.document = {
    ...documentFixture,
    status: "needs_review",
    processing_stage: "needs_human_review",
    validation: {valid: false, errors: ["发票号码缺失"], warnings: []},
    low_confidence_fields: ["invoice_number"],
    policy_result: {status: "warning", blockers: [], warnings: ["关键字段置信度偏低"], explanations: []}
  };

  renderReview();

  const card = await screen.findByLabelText("人工复核提醒");
  expect(within(card).getByRole("heading", {name: "需要人工复核"})).toBeInTheDocument();
  expect(within(card).getByText("发票号码缺失")).toBeInTheDocument();
  expect(within(card).getByText("关键字段置信度偏低")).toBeInTheDocument();
});

test("does not show stale submit approval when the current document needs line item review", async () => {
  mockApiState.document = {
    ...documentFixture,
    status: "ready",
    processing_stage: "needs_human_review",
    policy_status: "warning",
    low_confidence_fields: ["line_items"],
    field_confidence: {...documentFixture.field_confidence, line_items: 0.22},
    policy_result: {
      status: "warning",
      blockers: [],
      warnings: ["明细项目置信度偏低，需要人工复核"],
      explanations: ["企业卡核销：已按商户、日期、金额匹配企业卡交易"]
    }
  };
  mockApiState.agentRuns = [
    {
      id: "run-stale",
      document_id: "doc-1",
      status: "waiting_confirmation",
      created_at: "2026-07-01T10:10:00",
      public_rationale: "旧运行等待确认",
      observations: [],
      steps: []
    }
  ];

  renderReview();

  expect(await screen.findByLabelText("人工复核提醒")).toBeInTheDocument();
  expect(screen.queryByText("我准备提交这张报销单，请你确认")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "批准提交"})).not.toBeInTheDocument();
});

test("does not auto-run the agent when opening a document route", async () => {
  const user = userEvent.setup();
  const fetchMock = vi.fn(async () => ({
    ok: true,
    body: streamFrom(['data: {"type":"done","status":"completed","run_id":"r1"}\n\n'])
  }));
  vi.stubGlobal("fetch", fetchMock);

  renderReview({pathname: "/documents/doc-1", state: {autorun: true}});

  expect(await screen.findByRole("heading", {name: "智票风控 Agent 工作台"})).toBeInTheDocument();
  expect(fetchMock).not.toHaveBeenCalled();

  await user.click(screen.getByRole("button", {name: /让 Agent 处理这张票据/}));

  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test("continues the agent flow after a policy exception is explained", async () => {
  const user = userEvent.setup();
  mockApiState.document = {
    ...documentFixture,
    status: "needs_review",
    processing_stage: "needs_human_review",
    matched_transaction_id: "TX20260701002",
    policy_status: "blocked",
    policy_result: {
      status: "blocked",
      blockers: ["单笔金额超过 2000.00 元"],
      warnings: [],
      explanations: ["已按商户、日期、金额匹配企业卡交易"]
    },
    fields: {
      ...documentFixture.fields,
      seller_name: "杭城悦庭酒店管理有限公司",
      total_amount: 2388,
      category: "差旅住宿"
    }
  };
  vi.stubGlobal("prompt", vi.fn(() => "客户临时改签导致住宿超标，部门负责人已确认"));
  const fetchMock = vi.fn(async () => ({
    ok: true,
    body: streamFrom(['data: {"type":"done","status":"waiting_confirmation","run_id":"r-exception"}\n\n'])
  }));
  vi.stubGlobal("fetch", fetchMock);

  renderReview();

  const policyRegion = await screen.findByRole("region", {name: "政策校验"});
  await user.click(within(policyRegion).getByRole("button", {name: /说明例外/}));

  await waitFor(() => {
    expect(api.policyException).toHaveBeenCalledWith("doc-1", "客户临时改签导致住宿超标，部门负责人已确认");
  });
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/documents/doc-1/agent-run-stream",
      expect.objectContaining({method: "POST"})
    );
  });
});

test("keeps prior agent turns and sends typed instructions to the stream endpoint", async () => {
  const user = userEvent.setup();
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce({
      ok: true,
      body: streamFrom(['data: {"type":"done","status":"completed","run_id":"r1"}\n\n'])
    })
    .mockResolvedValueOnce({
      ok: true,
      body: streamFrom(['data: {"type":"done","status":"waiting_confirmation","run_id":"r2"}\n\n'])
    });
  vi.stubGlobal("fetch", fetchMock);
  renderReview();

  await user.click(await screen.findByRole("button", {name: /让 Agent 处理这张票据/}));
  expect(await screen.findByText("Agent 完成 · completed")).toBeInTheDocument();

  await user.type(screen.getByPlaceholderText("告诉 Agent 你想关注什么"), "请重点核对金额");
  await user.click(screen.getByRole("button", {name: "发送"}));

  expect(await screen.findByText("第 2 轮")).toBeInTheDocument();
  expect(screen.getByText("Agent 完成 · completed")).toBeInTheDocument();
  expect(screen.getByText("请重点核对金额")).toBeInTheDocument();
  expect(fetchMock).toHaveBeenLastCalledWith(
    "/api/documents/doc-1/agent-run-stream",
    expect.objectContaining({
      body: JSON.stringify({message: "请重点核对金额"})
    })
  );
});
