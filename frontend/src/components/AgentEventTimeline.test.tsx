import {act, fireEvent, render, screen, waitFor} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {AgentEventTimeline} from "./AgentEventTimeline";

test("shows concise agent events and hides redacted technical payload by default", async () => {
  render(
    <AgentEventTimeline
      events={[
        {
          type: "fallback_to_rules",
          message: "AI 服务暂时不可用，已自动切换到稳定模式继续处理。",
          reason: "Error code: 401 - Authentication Fails, Your api key: ****4000 is invalid"
        }
      ]}
    />
  );

  expect(screen.getByText("AI 服务暂时不可用，已自动切换到稳定模式继续处理。")).toBeInTheDocument();
  expect(screen.queryByText(/Authentication/)).not.toBeInTheDocument();
  expect(screen.queryByText(/4000/)).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", {name: "查看技术详情"}));
  expect(screen.getByText(/敏感信息已脱敏/)).toBeInTheDocument();
  expect(screen.queryByText(/Authentication/)).not.toBeInTheDocument();
});


test("renders first-person live narration, skeleton state, and typed final answer", async () => {
  vi.useFakeTimers();
  const {rerender} = render(<AgentEventTimeline running events={[]} />);

  expect(screen.getByText("Agent 正在理解 OCR 文本里的票据字段…")).toBeInTheDocument();

  rerender(
    <AgentEventTimeline
      running={false}
      events={[
        {type: "thinking_started"},
        {type: "thinking_done", tool_calls: ["match_transaction"]},
        {
          type: "tool_call_finished",
          tool_name: "match_transaction",
          status: "completed",
          summary: "我找到一笔金额、商户都一致的交易，已完成匹配 ✓"
        },
        {type: "final_answer", goal: "完成安全动作链"}
      ]}
    />
  );

  expect(screen.getByText("我正在分析这张票据，决定接下来做什么…")).toBeInTheDocument();
  expect(screen.getByText("我决定：接下来执行「匹配企业卡交易」")).toBeInTheDocument();
  expect(screen.getByText("我找到一笔金额、商户都一致的交易，已完成匹配 ✓")).toBeInTheDocument();

  await act(async () => {
    vi.runAllTimers();
  });
  expect(screen.getByText("完成安全动作链")).toBeInTheDocument();
  vi.useRealTimers();
});

test("describes the first phase as OCR-based field understanding", () => {
  render(<AgentEventTimeline events={[{type: "tool_call_started", tool_name: "extract_fields"}]} />);

  expect(screen.getByText("我在基于上传阶段 OCR 理解票据字段…")).toBeInTheDocument();
});

test("renders round dividers and user messages as conversation turns", () => {
  render(
    <AgentEventTimeline
      events={[
        {type: "round_divider", round: 2},
        {type: "user_message", message: "请重点核对金额和企业卡流水"}
      ]}
    />
  );

  expect(screen.getByText("第 2 轮")).toBeInTheDocument();
  const bubble = screen.getByText("请重点核对金额和企业卡流水").closest("li");
  expect(bubble).toHaveClass("event-user-row");
});

test("auto-scrolls to the latest event only while the viewer is near the bottom", async () => {
  const scrollIntoView = vi.fn();
  const originalScrollIntoView = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = scrollIntoView;

  const {rerender} = render(
    <AgentEventTimeline events={[{type: "thinking_started"}]} running />
  );

  const list = screen.getByLabelText("Agent 事件列表");
  Object.defineProperty(list, "scrollHeight", {value: 1000, configurable: true});
  Object.defineProperty(list, "clientHeight", {value: 400, configurable: true});
  Object.defineProperty(list, "scrollTop", {value: 600, writable: true, configurable: true});

  rerender(
    <AgentEventTimeline
      events={[
        {type: "thinking_started"},
        {type: "tool_call_started", tool_name: "match_transaction"}
      ]}
      running
    />
  );

  await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
  const callsAfterBottom = scrollIntoView.mock.calls.length;

  Object.defineProperty(list, "scrollTop", {value: 120, writable: true, configurable: true});
  fireEvent.scroll(list);
  rerender(
    <AgentEventTimeline
      events={[
        {type: "thinking_started"},
        {type: "tool_call_started", tool_name: "match_transaction"},
        {type: "tool_call_started", tool_name: "policy_check"}
      ]}
      running
    />
  );

  expect(scrollIntoView).toHaveBeenCalledTimes(callsAfterBottom);
  Element.prototype.scrollIntoView = originalScrollIntoView;
});
