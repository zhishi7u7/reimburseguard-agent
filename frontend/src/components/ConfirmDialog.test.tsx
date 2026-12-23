import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {ConfirmDialog} from "./ConfirmDialog";

function setup(overrides = {}) {
  const props = {
    open: true,
    title: "确认提交报销单",
    description: "高影响动作说明",
    riskLevel: "medium",
    snapshot: [["商户", "上海智造"] as [string, string]],
    plan: ["打开报销表单", "填写字段", "提交"],
    onCancel: vi.fn(),
    onConfirm: vi.fn(),
    onReject: vi.fn(),
    ...overrides
  };
  render(<ConfirmDialog {...props} />);
  return props;
}

test("renders snapshot and plan and approves", async () => {
  const props = setup();
  expect(screen.getByText("上海智造")).toBeInTheDocument();
  expect(screen.getByText("打开报销表单")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", {name: "批准提交"}));
  expect(props.onConfirm).toHaveBeenCalledOnce();
});

test("reveals a reason box before rejecting", async () => {
  const props = setup();
  await userEvent.click(screen.getByRole("button", {name: "驳回并说明"}));
  const box = screen.getByPlaceholderText(/金额与实际不符/);
  await userEvent.type(box, "金额不符");
  await userEvent.click(screen.getByRole("button", {name: "确认驳回"}));
  expect(props.onReject).toHaveBeenCalledWith("金额不符");
});
