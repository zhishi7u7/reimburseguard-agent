import {render, screen} from "@testing-library/react";
import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter} from "react-router-dom";
import {describe, expect, it, vi} from "vitest";
import {ToastProvider} from "../components/ToastProvider";
import {TaskCenter} from "./TaskCenter";

vi.mock("../lib/apiClient", () => ({
  api: {
    tasks: vi.fn(async () => [
      {
        id: "task-1234567890",
        type: "batch_upload",
        status: "completed",
        payload: {},
        total: 2,
        completed: 2,
        failed: 0,
        result: {},
        error: "",
        created_at: "2026-12-24T10:00:00",
        updated_at: "2026-12-24T10:00:02",
        items: [
          {id: "i1", task_id: "task-1234567890", idx: 0, name: "a.png", status: "completed", document_id: "doc-1", message: "OCR 完成", updated_at: "2026-12-24T10:00:01"},
          {id: "i2", task_id: "task-1234567890", idx: 1, name: "b.png", status: "completed", document_id: "doc-2", message: "OCR 完成", updated_at: "2026-12-24T10:00:02"}
        ]
      }
    ]),
    documents: vi.fn(async () => [])
  }
}));

describe("TaskCenter", () => {
  it("renders task progress, item links and batch tools", async () => {
    const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
    render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <MemoryRouter>
            <TaskCenter />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.getByRole("heading", {name: "异步任务中心"})).toBeInTheDocument();
    expect(await screen.findByText("批量上传 OCR")).toBeInTheDocument();
    expect(screen.getByText(/进度 100%/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", {name: "打开工作台"})).toHaveLength(2);
  });
});
