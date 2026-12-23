import {render, screen, within} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {ArtifactPanel} from "./ArtifactPanel";
import type {DocumentRecord} from "../types";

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
  extraction_source: "rules",
  field_confidence: {seller_name: 0.9},
  field_sources: {},
  low_confidence_fields: [],
  matched_transaction_id: null,
  match_result: {},
  policy_status: "unchecked",
  policy_result: {},
  processing_stage: "extracted",
  source_channel: "upload",
  system_notices: [
    {level: "warning", source: "ocr", message: "OCR 降级", technical_detail: "engine fallback"},
    {level: "warning", source: "ocr", message: "OCR 降级", technical_detail: "engine fallback"},
    {
      level: "warning",
      source: "llm",
      message: "AI 服务暂时不可用，请检查本机环境变量中的 API Key",
      technical_detail: "auth failure"
    }
  ]
} as unknown as DocumentRecord;

test("deduplicates notices and hides fallback notice already explained by agent", () => {
  render(
    <ArtifactPanel
      document={documentFixture}
      hiddenNoticeMessages={["AI 服务暂时不可用，请检查本机环境变量中的 API Key"]}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getAllByText("OCR 降级")).toHaveLength(1);
  expect(screen.queryByText("AI 服务暂时不可用，请检查本机环境变量中的 API Key")).not.toBeInTheDocument();
});

test("renders a real receipt snapshot with source badge, confidence and original preview", () => {
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        filename: "invoice.png",
        extraction_source: "llm",
        field_confidence: {
          seller_name: 0.86,
          issue_date: 0.81,
          total_amount: 0.96,
          category: 0.74
        }
      }}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getByText("AI 抽取")).toBeInTheDocument();
  expect(screen.getByText("¥109.00")).toBeInTheDocument();
  expect(screen.getByText("上海智造科技有限公司")).toBeInTheDocument();
  expect(screen.getByText(/整体置信度/)).toBeInTheDocument();
  expect(screen.getByAltText("原始票据缩略图")).toHaveAttribute("src", "/api/documents/doc-1/original");
  expect(screen.getByRole("button", {name: /查看原始票据大图/})).toBeInTheDocument();
});

test("renders a PDF original preview from filename and opens the same original in the lightbox", async () => {
  render(
    <ArtifactPanel
      document={{...documentFixture, filename: "invoice.pdf"}}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getByTitle("原始票据 PDF 预览")).toHaveAttribute("src", "/api/documents/doc-1/original");

  await userEvent.click(screen.getByRole("button", {name: /查看原始票据大图/}));

  expect(screen.getByRole("dialog", {name: "原始票据"})).toBeInTheDocument();
  expect(screen.getByTitle("原始票据")).toHaveAttribute("src", "/api/documents/doc-1/original");
});

test("renders text email receipts directly in the original lightbox", async () => {
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        filename: "mail_20260628_cloud_service.txt",
        source_channel: "inbox_intake",
        ocr_text: "企业电子账单凭证\n销售方名称: 北京智联云服务有限公司\n价税合计 ￥1180.00"
      }}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  await userEvent.click(screen.getByRole("button", {name: /查看原始票据大图/}));

  const dialog = screen.getByRole("dialog", {name: "原始票据"});
  expect(dialog).toBeInTheDocument();
  expect(within(dialog).getByText(/企业电子账单凭证/)).toBeInTheDocument();
  expect(within(dialog).getByText(/北京智联云服务有限公司/)).toBeInTheDocument();
  expect(screen.queryByText(/该原件类型不适合内嵌预览/)).not.toBeInTheDocument();
});

test("shows which artifact card the agent is actively updating", () => {
  render(
    <ArtifactPanel
      document={documentFixture}
      activeTarget="policy"
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getByText("Agent 正在更新此处…")).toBeInTheDocument();
  expect(screen.getByRole("region", {name: "政策校验"})).toHaveClass("is-active-target");
});

test("does not show validation passed while uploaded fields are still being understood", () => {
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        filename: "uploaded.pdf",
        status: "uploaded",
        extraction_source: "ocr_ready",
        fields: {
          ...documentFixture.fields,
          document_type: "未知",
          seller_name: "",
          invoice_number: "",
          issue_date: "",
          subtotal_amount: null,
          tax_amount: null,
          total_amount: null,
          category: "",
          payment_method: ""
        },
        validation: {valid: true, errors: [], warnings: []},
        field_confidence: {},
        low_confidence_fields: [],
        processing_stage: "uploaded"
      }}
      activeTarget="fields"
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  const fieldsRegion = screen.getByRole("region", {name: "结构化字段"});
  expect(within(fieldsRegion).getByText("字段理解中")).toBeInTheDocument();
  expect(within(fieldsRegion).queryByText("校验通过")).not.toBeInTheDocument();
});

test("shows human follow-up actions inside the policy card for duplicate suspicion", async () => {
  const onConfirmNotDuplicate = vi.fn();
  const onEscalatePolicy = vi.fn();
  const onExplainException = vi.fn();
  const onAbandon = vi.fn();
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        duplicate_of: "doc-existing",
        policy_status: "blocked",
        processing_stage: "needs_human_review",
        policy_result: {
          status: "blocked",
          blockers: ["疑似重复报销"],
          warnings: ["疑似重复票据，已存在记录 doc-existing"],
          explanations: ["当前票据与历史记录 doc-existing 命中重复规则"]
        }
      }}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
      onConfirmNotDuplicate={onConfirmNotDuplicate}
      onEscalatePolicy={onEscalatePolicy}
      onExplainException={onExplainException}
      onAbandon={onAbandon}
    />
  );

  const policyRegion = screen.getByRole("region", {name: "政策校验"});
  expect(within(policyRegion).getByText("需要人工处理")).toBeInTheDocument();
  expect(within(policyRegion).getByText(/Agent 已暂停自动提交/)).toBeInTheDocument();

  await userEvent.click(within(policyRegion).getByRole("button", {name: /确认非重复/}));
  await userEvent.click(within(policyRegion).getByRole("button", {name: /转交审批/}));
  await userEvent.click(within(policyRegion).getByRole("button", {name: /说明例外/}));
  await userEvent.click(within(policyRegion).getByRole("button", {name: /放弃本张/}));

  expect(onConfirmNotDuplicate).toHaveBeenCalledTimes(1);
  expect(onEscalatePolicy).toHaveBeenCalledTimes(1);
  expect(onExplainException).toHaveBeenCalledTimes(1);
  expect(onAbandon).toHaveBeenCalledTimes(1);
});

test("hides policy follow-up actions after a duplicate receipt is abandoned", () => {
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        status: "abandoned",
        duplicate_of: "doc-existing",
        policy_status: "blocked",
        processing_stage: "abandoned",
        policy_result: {
          status: "blocked",
          blockers: ["疑似重复报销", "人工放弃处理"],
          warnings: ["疑似重复票据，已存在记录 doc-existing"],
          explanations: ["当前票据与历史记录 doc-existing 命中重复规则"]
        }
      }}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
      onConfirmNotDuplicate={vi.fn()}
      onEscalatePolicy={vi.fn()}
      onExplainException={vi.fn()}
      onAbandon={vi.fn()}
    />
  );

  const policyRegion = screen.getByRole("region", {name: "政策校验"});
  expect(within(policyRegion).queryByText("需要人工处理")).not.toBeInTheDocument();
  expect(within(policyRegion).queryByRole("button", {name: /放弃本张/})).not.toBeInTheDocument();
  expect(within(policyRegion).getByText("人工放弃处理")).toBeInTheDocument();
});

test("renders reimbursement mode controls and saves personal payment info", async () => {
  const user = userEvent.setup();
  const onSetReimbursement = vi.fn();
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        reimbursement_mode: "personal",
        reimbursement_mode_source: "auto",
        reimbursement_info: {reimburser_name: "", payee_account: "", payee_bank: ""},
        policy_status: "blocked",
        policy_result: {
          status: "blocked",
          blockers: ["个人垫付需填写报销人与收款账户信息"],
          warnings: [],
          explanations: ["个人垫付：无需匹配企业卡交易"]
        }
      } as DocumentRecord}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
      onSetReimbursement={onSetReimbursement}
    />
  );

  const modeRegion = screen.getByRole("region", {name: "报销模式"});
  expect(within(modeRegion).getByText("Agent 已判定")).toBeInTheDocument();
  expect(within(modeRegion).getByRole("button", {name: "个人垫付"})).toHaveAttribute("aria-pressed", "true");
  expect(within(modeRegion).getByLabelText("报销人姓名")).toBeInTheDocument();

  await user.click(within(modeRegion).getByRole("button", {name: "企业卡核销"}));
  expect(onSetReimbursement).toHaveBeenCalledWith({mode: "corporate"});

  await user.type(within(modeRegion).getByLabelText("报销人姓名"), "陈晨");
  await user.tab();
  expect(onSetReimbursement).toHaveBeenLastCalledWith({
    info: {reimburser_name: "陈晨", payee_account: "", payee_bank: ""}
  });
});

test("lets the pending auto reimbursement mode trigger agent matching", async () => {
  const user = userEvent.setup();
  const onRematch = vi.fn();
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        reimbursement_mode: "unset",
        reimbursement_mode_source: "auto",
        reimbursement_info: {reimburser_name: "", payee_account: "", payee_bank: ""}
      } as DocumentRecord}
      onSave={vi.fn()}
      onRematch={onRematch}
      onRecheckPolicy={vi.fn()}
    />
  );

  const modeRegion = screen.getByRole("region", {name: "报销模式"});
  await user.click(within(modeRegion).getByRole("button", {name: /Agent 自动判定/}));

  expect(onRematch).toHaveBeenCalledTimes(1);
});

test("continues agent evaluation from the personal reimbursement card with current payment info", async () => {
  const user = userEvent.setup();
  const onContinueReimbursement = vi.fn();
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        reimbursement_mode: "personal",
        reimbursement_mode_source: "auto",
        reimbursement_info: {reimburser_name: "", payee_account: "", payee_bank: ""}
      } as DocumentRecord}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
      onContinueReimbursement={onContinueReimbursement}
    />
  );

  const modeRegion = screen.getByRole("region", {name: "报销模式"});
  await user.type(within(modeRegion).getByLabelText("报销人姓名"), "陈晨");
  await user.type(within(modeRegion).getByLabelText("收款账户号"), "15364474063");
  await user.type(within(modeRegion).getByLabelText("开户行·渠道"), "支付宝");
  await user.click(within(modeRegion).getByRole("button", {name: /保存收款信息并继续/}));

  expect(onContinueReimbursement).toHaveBeenCalledWith({
    reimburser_name: "陈晨",
    payee_account: "15364474063",
    payee_bank: "支付宝"
  });
});

test("flashes the receipt snapshot when reading fields completes", () => {
  render(
    <ArtifactPanel
      document={documentFixture}
      flash={{target: "snapshot" as never, nonce: 1}}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getByRole("region", {name: "票据快照"})).toHaveClass("is-flash");
});

test("shows an OCR-ready placeholder while keeping the original receipt preview visible", () => {
  render(
    <ArtifactPanel
      document={{
        ...documentFixture,
        filename: "uploaded.pdf",
        status: "uploaded",
        ocr_text: "销售方名称: 上海智造科技有限公司",
        extraction_source: "ocr_ready",
        fields: {
          ...documentFixture.fields,
          document_type: "未知",
          seller_name: "",
          invoice_number: "",
          issue_date: "",
          subtotal_amount: null,
          tax_amount: null,
          total_amount: null,
          category: "",
          payment_method: ""
        },
        validation: {valid: true, errors: [], warnings: []},
        field_confidence: {},
        low_confidence_fields: [],
        processing_stage: "uploaded"
      }}
      onSave={vi.fn()}
      onRematch={vi.fn()}
      onRecheckPolicy={vi.fn()}
    />
  );

  expect(screen.getByText("OCR 已完成")).toBeInTheDocument();
  expect(screen.getByText("OCR 已就绪，等待 Agent 理解字段")).toBeInTheDocument();
  expect(screen.getByText("上传阶段已经提取原文；去左侧点「让 Agent 处理」开始字段理解、匹配与政策校验。")).toBeInTheDocument();
  expect(screen.getByRole("region", {name: "结构化字段"})).toHaveTextContent("等待 Agent 理解字段");
  expect(screen.getByRole("region", {name: "结构化字段"})).not.toHaveTextContent("校验通过");
  expect(screen.getByTitle("原始票据 PDF 预览")).toHaveAttribute("src", "/api/documents/doc-1/original");
});
