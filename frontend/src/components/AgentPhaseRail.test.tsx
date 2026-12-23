import {render, screen} from "@testing-library/react";
import {AgentPhaseRail} from "./AgentPhaseRail";
import {derivePhaseStates} from "../lib/agentNarration";
import type {SseEvent} from "../types";

test("derives done for completed phases and blocked for a rejected phase", () => {
  const events: SseEvent[] = [
    {type: "run_started", run_id: "r1"},
    {type: "tool_call_finished", tool_name: "match_transaction", status: "completed"},
    {type: "tool_call_finished", tool_name: "policy_check", status: "blocked"}
  ];
  const states = derivePhaseStates(events, false);
  expect(states.matching).toBe("done");
  expect(states.policy).toBe("blocked");
});

test("keeps the current phase active while running", () => {
  const events: SseEvent[] = [
    {type: "run_started", run_id: "r1"},
    {type: "tool_call_started", tool_name: "match_transaction"}
  ];
  const states = derivePhaseStates(events, true);
  expect(states.matching).toBe("active");
  expect(states.reading).toBe("done");
});

test("renders all five phases", () => {
  render(<AgentPhaseRail events={[]} running={false} />);
  expect(screen.getByText("理解字段")).toBeInTheDocument();
  expect(screen.getByText("匹配交易")).toBeInTheDocument();
  expect(screen.getByText("政策校验")).toBeInTheDocument();
  expect(screen.getByText("准备提交")).toBeInTheDocument();
  expect(screen.getByText("完成")).toBeInTheDocument();
});

test("marks human review tool completion as a visible review phase", () => {
  const events: SseEvent[] = [
    {type: "tool_call_started", tool_name: "policy_check"},
    {type: "tool_call_finished", tool_name: "request_human_review", status: "completed"}
  ];

  const states = derivePhaseStates(events, false);

  expect(states.policy).toBe("review");
  render(<AgentPhaseRail events={events} running={false} />);
  expect(screen.getByLabelText("政策校验：需人工复核")).toBeInTheDocument();
});
