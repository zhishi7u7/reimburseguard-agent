import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {ApprovalCard} from "./ApprovalCard";
import type {DocumentRecord} from "../types";

const doc = {
  fields: {seller_name: "上海智造科技有限公司", total_amount: 109, category: "办公/云服务", invoice_number: "12345678"}
} as unknown as DocumentRecord;

test("shows the submission snapshot and fires approve / reject", async () => {
  const onApprove = vi.fn();
  const onReject = vi.fn();
  render(<ApprovalCard document={doc} onApprove={onApprove} onReject={onReject} />);

  expect(screen.getByText("我准备提交这张报销单，请你确认")).toBeInTheDocument();
  expect(screen.getByText("上海智造科技有限公司")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", {name: "批准提交"}));
  expect(onApprove).toHaveBeenCalledOnce();
  await userEvent.click(screen.getByRole("button", {name: "驳回并说明"}));
  expect(onReject).toHaveBeenCalledOnce();
});
