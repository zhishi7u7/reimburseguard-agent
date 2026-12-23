import {fireEvent, render, screen} from "@testing-library/react";
import {Lightbox} from "./Lightbox";

test("renders an enlarged evidence image and closes from the overlay", () => {
  const onClose = vi.fn();

  render(<Lightbox open src="/api/documents/doc-1/original" filename="invoice.png" title="原始票据" onClose={onClose} />);

  expect(screen.getByRole("dialog", {name: "原始票据"})).toBeInTheDocument();
  expect(screen.getByAltText("原始票据")).toHaveAttribute("src", "/api/documents/doc-1/original");

  fireEvent.click(screen.getByRole("button", {name: "关闭预览"}));

  expect(onClose).toHaveBeenCalledTimes(1);
});

test("does not render when closed and supports Escape dismissal", () => {
  const onClose = vi.fn();
  const {rerender} = render(<Lightbox open={false} src="/x.png" title="截图证据" onClose={onClose} />);

  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

  rerender(<Lightbox open src="/x.png" title="截图证据" onClose={onClose} />);
  fireEvent.keyDown(window, {key: "Escape"});

  expect(onClose).toHaveBeenCalledTimes(1);
});

test("chooses the preview type from filename when the original URL has no suffix", () => {
  const onClose = vi.fn();
  const {rerender} = render(
    <Lightbox open src="/api/documents/doc-pdf/original" filename="增值税发票.pdf" title="PDF 原件" onClose={onClose} />
  );

  expect(screen.getByTitle("PDF 原件")).toHaveAttribute("src", "/api/documents/doc-pdf/original");
  expect(screen.queryByAltText("PDF 原件")).not.toBeInTheDocument();

  rerender(<Lightbox open src="/api/documents/doc-txt/original" filename="receipt.txt" title="文本原件" onClose={onClose} />);

  expect(screen.getByRole("link", {name: "在新标签打开原件"})).toHaveAttribute("href", "/api/documents/doc-txt/original");
});
