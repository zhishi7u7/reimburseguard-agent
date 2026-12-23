import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {FileDropzone} from "./FileDropzone";

test("accepts multiple files and shows their names", async () => {
  const onFiles = vi.fn();
  const files = [
    new File(["invoice"], "invoice.pdf", {type: "application/pdf"}),
    new File(["receipt"], "receipt.png", {type: "image/png"})
  ];

  render(<FileDropzone onFiles={onFiles} uploading={false} />);

  await userEvent.upload(screen.getByLabelText("选择票据文件"), files);

  expect(onFiles).toHaveBeenCalledWith(files);
  expect(screen.getByText("invoice.pdf")).toBeInTheDocument();
  expect(screen.getByText("receipt.png")).toBeInTheDocument();
});

test("shows upload progress and then OCR-ready status", () => {
  const {rerender} = render(<FileDropzone onFiles={vi.fn()} uploading uploadProgress={42} uploadStage="uploading" />);

  expect(screen.getByText("上传 42%")).toBeInTheDocument();
  expect(screen.getByRole("progressbar", {name: "票据上传进度"})).toHaveAttribute("aria-valuenow", "42");

  rerender(<FileDropzone onFiles={vi.fn()} uploading={false} uploadProgress={100} uploadStage="done" />);

  expect(screen.getByText("已上传并完成 OCR，等待 Agent 理解字段")).toBeInTheDocument();
  expect(screen.queryByText(/AI 正在理解字段/)).not.toBeInTheDocument();
});
