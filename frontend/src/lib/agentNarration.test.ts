import {describe, expect, test} from "vitest";
import {currentRoundEvents, derivePhaseStates, narrateAgentEvent, toolLabel} from "./agentNarration";

describe("agent narration", () => {
  test("maps hidden SSE events into first-person Chinese narration", () => {
    expect(narrateAgentEvent({type: "thinking_started"}).title).toBe("我正在分析这张票据，决定接下来做什么…");
    expect(narrateAgentEvent({type: "thinking_done", tool_calls: ["match_transaction"]}).title).toBe(
      "我决定：接下来执行「匹配企业卡交易」"
    );
    expect(narrateAgentEvent({type: "tool_call_started", tool_name: "policy_check"}).title).toBe(
      "我在执行报销政策校验…"
    );
    expect(
      narrateAgentEvent({
        type: "tool_call_finished",
        tool_name: "match_transaction",
        status: "completed",
        summary: "我找到一笔匹配度 94% 的企业卡交易。"
      }).title
    ).toBe("我找到一笔匹配度 94% 的企业卡交易。");
    expect(narrateAgentEvent({type: "waiting_confirmation"}).tone).toBe("blocked");
    expect(toolLabel("submit_expense_form")).toBe("浏览器提交报销表单");
  });

  test("derives phase state from the current conversation round only", () => {
    const events = [
      {type: "round_divider", round: 1},
      {type: "tool_call_finished", tool_name: "prepare_browser_submission", status: "completed"},
      {type: "done", status: "waiting_confirmation"},
      {type: "round_divider", round: 2},
      {type: "user_message", message: "请重新核对金额"},
      {type: "tool_call_started", tool_name: "extract_fields"}
    ];

    const current = currentRoundEvents(events);
    expect(current.map((event) => event.type)).toEqual(["user_message", "tool_call_started"]);
    expect(derivePhaseStates(current, true).reading).toBe("active");
    expect(derivePhaseStates(current, true).submitting).toBe("pending");
  });
});
