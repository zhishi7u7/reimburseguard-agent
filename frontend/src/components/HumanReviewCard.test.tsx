import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {HumanReviewCard} from "./HumanReviewCard";
import type {DocumentRecord} from "../types";

const documentFixture = {
  id: "doc-review",
  filename: "receipt.txt",
  created_at: "2026-07-01T10:00:00",
  status: "needs_review",
  ocr_text: "小票 合计 42.50",
  fields: {
    document_type: "小票",
    seller_name: "城南咖啡",
    invoice_code: "",
    invoice_number: "",
    issue_date: "2026-07-01",
    buyer_name: "",
    buyer_tax_id: "",
    subtotal_amount: null,
    tax_amount: null,
    total_amount: 42.5,
    category: "餐饮",
    payment_method: "企业卡",
    line_items: [],
    confidence: 0.58,
    notes: []
  },
  validation: {valid: false, errors: ["发票号码缺失"], warnings: ["消费类别待确认"]},
  duplicate_of: null,
  extraction_source: "rules",
  field_confidence: {seller_name: 0.72, invoice_number: 0.22},
  field_sources: {},
  low_confidence_fields: ["invoice_number"],
  matched_transaction_id: null,
  match_result: {},
  policy_status: "warning",
  policy_result: {status: "warning", blockers: [], warnings: ["关键字段置信度偏低"], explanations: []},
  processing_stage: "needs_human_review",
  source_channel: "upload",
  system_notices: []
} as unknown as DocumentRecord;

test("summarizes why a receipt needs human review and suggests next action", () => {
  render(<HumanReviewCard document={documentFixture} />);

  expect(screen.getByRole("heading", {name: "需要人工复核"})).toBeInTheDocument();
  expect(screen.getByText("发票号码缺失")).toBeInTheDocument();
  expect(screen.getByText("关键字段置信度偏低")).toBeInTheDocument();
  expect(screen.getByText(/保存并让 Agent 重新评估/)).toBeInTheDocument();
});

test("groups review blockers by type and exposes direct actions", async () => {
  const onFocusField = vi.fn();
  const onConfirmNotDuplicate = vi.fn();
  const onRecheckPolicy = vi.fn();
  const onEscalatePolicy = vi.fn();
  const onExplainException = vi.fn();

  render(
    <HumanReviewCard
      document={{
        ...documentFixture,
        duplicate_of: "existing-doc-1",
        policy_status: "blocked",
        policy_result: {
          status: "blocked",
          blockers: ["单笔金额超过住宿标准"],
          warnings: ["关键字段置信度偏低"],
          explanations: []
        }
      }}
      onFocusField={onFocusField}
      onConfirmNotDuplicate={onConfirmNotDuplicate}
      onRecheckPolicy={onRecheckPolicy}
      onEscalatePolicy={onEscalatePolicy}
      onExplainException={onExplainException}
    />
  );

  expect(screen.getByRole("heading", {name: "疑似重复票据"})).toBeInTheDocument();
  expect(screen.getByText(/existing-doc-1/)).toBeInTheDocument();
  expect(screen.getByRole("heading", {name: "低置信度字段"})).toBeInTheDocument();
  expect(screen.getByRole("heading", {name: "政策风险"})).toBeInTheDocument();
  expect(screen.getByRole("heading", {name: "校验错误"})).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", {name: "定位到发票号码"}));
  expect(onFocusField).toHaveBeenCalledWith("invoice_number");

  await userEvent.click(screen.getByRole("button", {name: "确认非重复继续"}));
  expect(onConfirmNotDuplicate).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByRole("button", {name: "重新校验"}));
  expect(onRecheckPolicy).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByRole("button", {name: "转交审批"}));
  expect(onEscalatePolicy).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByRole("button", {name: "说明例外原因"}));
  expect(onExplainException).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByRole("button", {name: "定位到发票号码字段"}));
  expect(onFocusField).toHaveBeenCalledWith("invoice_number");
});
