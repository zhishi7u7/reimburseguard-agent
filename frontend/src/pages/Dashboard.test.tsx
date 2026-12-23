import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {MemoryRouter, Route, Routes, useLocation} from "react-router-dom";
import {Dashboard} from "./Dashboard";
import {ToastProvider} from "../components/ToastProvider";
import {api} from "../lib/apiClient";

const mockApiState = vi.hoisted(() => ({
  documents: [
    {
      id: "doc-1",
      filename: "invoice.txt",
      created_at: "2026-07-01T10:00:00",
      status: "ready",
      ocr_text: "",
      fields: {
        document_type: "发票",
        seller_name: "上海智造科技有限公司",
        invoice_code: "",
        invoice_number: "12345678",
        issue_date: "2026-07-01",
        buyer_name: "",
        buyer_tax_id: "",
        subtotal_amount: 100,
        tax_amount: 9,
        total_amount: 109,
        category: "办公/云服务",
        payment_method: "企业卡",
        line_items: [],
        confidence: 0.9,
        notes: []
      },
      validation: {valid: true, errors: [], warnings: []},
      duplicate_of: null,
      extraction_source: "llm",
      field_confidence: {},
      field_sources: {},
      low_confidence_fields: [],
      matched_transaction_id: null,
      match_result: {},
      policy_status: "pass",
      policy_result: {},
      processing_stage: "auto_ready",
      source_channel: "upload",
      system_notices: []
    }
  ]
}));

vi.mock("../lib/apiClient", () => ({
  api: {
    dashboard: vi.fn(async () => ({
      total_documents: 1,
      automation_rate: 0,
      blocked_count: 0,
      needs_review_count: 0,
      auto_ready_count: 0,
      agent_handled_count: 1,
      agent_success_count: 1,
      agent_success_rate: 1,
      estimated_minutes_saved: 0,
      funnel: {},
      category_spend: {}
    })),
    documents: vi.fn(async () => mockApiState.documents),
    transactions: vi.fn(async () => []),
    recentAudit: vi.fn(async () => [
      {
        id: "audit-1",
        document_id: "doc-1",
        document_filename: "invoice.txt",
        created_at: "2026-07-01T10:00:00",
        event_type: "agent_tool_executed",
        title: "Agent 工具 match_transaction 状态：completed",
        detail: {},
        agent_sentence: "Agent 刚刚处理了 invoice.txt：完成交易匹配"
      }
    ]),
    seedTransactions: vi.fn(async () => []),
    inboxIntake: vi.fn(async () => ({documents: mockApiState.documents})),
    resetDemo: vi.fn(async () => ({deleted: {documents: 2}, message: "演示数据已重置"})),
    uploadDocument: vi.fn(),
    uploadBatch: vi.fn()
  }
}));

function renderDashboard() {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter>
          <Routes>
            <Route path="/" element={<><Dashboard /><LocationProbe /></>} />
            <Route path="/documents/:documentId" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

function LocationProbe() {
  const location = useLocation();
  return <span data-testid="location-probe">{location.pathname}</span>;
}

function baseDocument(id = "doc-1", filename = "invoice.txt") {
  return {
    id,
    filename,
    created_at: "2026-07-01T10:00:00",
    status: id === "doc-uploaded" ? "uploaded" : "ready",
    ocr_text: id === "doc-uploaded" ? "销售方名称: 待理解商户" : "",
    fields: {
      document_type: id === "doc-uploaded" ? "未知" : "发票",
      seller_name: id === "doc-uploaded" ? "" : "上海智造科技有限公司",
      invoice_code: "",
      invoice_number: id === "doc-uploaded" ? "" : "12345678",
      issue_date: id === "doc-uploaded" ? "" : "2026-07-01",
      buyer_name: "",
      buyer_tax_id: "",
      subtotal_amount: id === "doc-uploaded" ? null : 100,
      tax_amount: id === "doc-uploaded" ? null : 9,
      total_amount: id === "doc-uploaded" ? null : 109,
      category: id === "doc-uploaded" ? "" : "办公/云服务",
      payment_method: id === "doc-uploaded" ? "" : "企业卡",
      line_items: [],
      confidence: 0.9,
      notes: []
    },
    validation: {valid: true, errors: [], warnings: []},
    duplicate_of: null,
    extraction_source: id === "doc-uploaded" ? "ocr_ready" : "llm",
    field_confidence: {},
    field_sources: {},
    low_confidence_fields: [],
    matched_transaction_id: null,
    match_result: {},
    policy_status: id === "doc-uploaded" ? "unchecked" : "pass",
    policy_result: {},
    processing_stage: id === "doc-uploaded" ? "uploaded" : "auto_ready",
    source_channel: "upload",
    system_notices: []
  };
}

beforeEach(() => {
  mockApiState.documents = [baseDocument()];
  vi.mocked(api.uploadDocument).mockReset();
  vi.mocked(api.uploadBatch).mockReset();
});

test("keeps a single uploaded receipt in the queue and prompts the user to hand it to Agent", async () => {
  const uploaded = baseDocument("doc-uploaded", "uploaded.txt");
  vi.mocked(api.uploadDocument).mockImplementationOnce(async (_file, onProgress) => {
    onProgress?.(40);
    onProgress?.(100);
    mockApiState.documents = [uploaded, ...mockApiState.documents];
    return uploaded;
  });

  renderDashboard();

  await userEvent.upload(screen.getByLabelText("选择票据文件"), new File(["invoice"], "uploaded.txt", {type: "text/plain"}));

  expect(await screen.findByText("刚导入")).toBeInTheDocument();
  expect(await screen.findByText("uploaded.txt")).toBeInTheDocument();
  expect((await screen.findAllByText(/待 Agent 理解字段/)).length).toBeGreaterThan(0);
  expect(await screen.findByText("已上传并完成 OCR，进入工作台后点击按钮让 Agent 理解字段")).toBeInTheDocument();
  expect(screen.getByTestId("location-probe")).toHaveTextContent("/");
});

test("focuses dashboard on receipt upload and groups secondary actions", async () => {
  const {container} = renderDashboard();

  expect(screen.getByRole("heading", {name: "上传票据"})).toBeInTheDocument();
  expect(await screen.findByRole("heading", {name: "票据队列"})).toBeInTheDocument();
  expect(screen.getByRole("button", {name: "演示数据"})).toBeInTheDocument();
  expect(screen.getByRole("button", {name: "查看更多数据"})).toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "生成交易池"})).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", {name: "Agent 动态"})).not.toBeInTheDocument();
  expect(await screen.findByText(/可自动提交/)).toBeInTheDocument();

  const text = container.textContent || "";
  expect(text.indexOf("上传票据")).toBeLessThan(text.indexOf("票据队列"));
  expect(text.indexOf("票据队列")).toBeLessThan(text.indexOf("Agent 成功率"));

  await userEvent.click(screen.getByRole("button", {name: "查看更多数据"}));
  expect(await screen.findByRole("heading", {name: "Agent 动态"})).toBeInTheDocument();
  expect(await screen.findByText("Agent 刚刚处理了 invoice.txt：完成交易匹配")).toBeInTheDocument();
  expect(screen.getByTitle("交给 Agent 处理的票据中，自动到可提交/已提交的占比")).toHaveTextContent("100%");
});

test("resets demo data after confirmation from dashboard demo panel", async () => {
  const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
  renderDashboard();

  await userEvent.click(screen.getByRole("button", {name: "演示数据"}));
  await userEvent.click(await screen.findByRole("button", {name: "重置演示数据"}));

  expect(confirmSpy).toHaveBeenCalled();
  expect(api.resetDemo).toHaveBeenCalledTimes(1);
  expect(await screen.findByText("演示数据已重置，可以重新开始现场演示")).toBeInTheDocument();

  confirmSpy.mockRestore();
});

test("highlights documents just imported from inbox", async () => {
  renderDashboard();

  await userEvent.click(screen.getByRole("button", {name: "演示数据"}));
  await userEvent.click(await screen.findByRole("button", {name: "收件箱采集"}));

  expect(await screen.findByText("刚导入")).toBeInTheDocument();
});
