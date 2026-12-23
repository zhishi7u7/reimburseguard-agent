import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {ToastProvider, useToast} from "./ToastProvider";

function Demo() {
  const toast = useToast();
  return (
    <div>
      <button onClick={() => toast.success("处理完成")}>show</button>
      <button onClick={() => {
        toast.error("请求失败", "HTTP 500 {\"detail\":\"boom\"}");
        toast.error("请求失败", "HTTP 500 {\"detail\":\"boom\"}");
      }}>
        duplicate
      </button>
      <button onClick={() => {
        toast.info("第一条");
        toast.info("第二条");
        toast.info("第三条");
        toast.info("第四条");
      }}>
        many
      </button>
    </div>
  );
}

test("renders success toast through provider", async () => {
  render(
    <ToastProvider>
      <Demo />
    </ToastProvider>
  );

  await userEvent.click(screen.getByRole("button", {name: "show"}));

  expect(screen.getByRole("status")).toHaveTextContent("处理完成");
});

test("deduplicates same message and exposes technical detail on demand", async () => {
  render(
    <ToastProvider>
      <Demo />
    </ToastProvider>
  );

  await userEvent.click(screen.getByRole("button", {name: "duplicate"}));

  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(screen.getByRole("status")).toHaveTextContent("请求失败 ×2");
  expect(screen.queryByText(/"detail"/)).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", {name: "技术详情"}));

  expect(screen.getByText(/HTTP 500/)).toBeInTheDocument();
});

test("keeps at most three toasts visible", async () => {
  render(
    <ToastProvider>
      <Demo />
    </ToastProvider>
  );

  await userEvent.click(screen.getByRole("button", {name: "many"}));

  expect(screen.getAllByRole("status")).toHaveLength(3);
  expect(screen.queryByText("第一条")).not.toBeInTheDocument();
  expect(screen.getByText("第四条")).toBeInTheDocument();
});
