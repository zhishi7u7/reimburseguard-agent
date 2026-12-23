import type {SseEvent} from "../types";

export type AgentTone = "idle" | "thinking" | "acting" | "done" | "blocked" | "failed";

const TOOL_LABELS: Record<string, string> = {
  extract_fields: "理解 OCR 并抽取字段",
  match_transaction: "匹配企业卡交易",
  policy_check: "执行报销政策校验",
  request_human_review: "转人工复核",
  prepare_browser_submission: "准备浏览器提交",
  submit_expense_form: "浏览器提交报销表单"
};

const TOOL_STARTED: Record<string, string> = {
  extract_fields: "我在基于上传阶段 OCR 理解票据字段…",
  match_transaction: "我在核对企业卡交易记录…",
  policy_check: "我在执行报销政策校验…",
  request_human_review: "我在把这张票据转给人工复核…",
  prepare_browser_submission: "我在整理提交前字段快照…",
  submit_expense_form: "我准备打开浏览器填写报销表单…"
};

export function toolLabel(toolName: unknown) {
  const key = String(toolName || "");
  return TOOL_LABELS[key] || key || "未知工具";
}

export type PhaseId = "reading" | "matching" | "policy" | "submitting" | "done";
export type PhaseStatus = "pending" | "active" | "done" | "blocked" | "review";

export const AGENT_PHASES: Array<{id: PhaseId; label: string; hint: string}> = [
  {id: "reading", label: "理解字段", hint: "基于上传 OCR 抽取结构化字段"},
  {id: "matching", label: "匹配交易", hint: "关联企业卡流水"},
  {id: "policy", label: "政策校验", hint: "判断合规风险"},
  {id: "submitting", label: "准备提交", hint: "生成提交计划"},
  {id: "done", label: "完成", hint: "留痕归档"}
];

const TOOL_PHASE: Record<string, PhaseId> = {
  extract_fields: "reading",
  match_transaction: "matching",
  policy_check: "policy",
  prepare_browser_submission: "submitting",
  submit_expense_form: "submitting",
  request_human_review: "policy"
};

export function phaseOfEvent(event: SseEvent): PhaseId | null {
  if (event.type === "run_started" || event.type === "plan_ready" || event.type === "thinking_started") {
    return "reading";
  }
  if (event.type === "thinking_done") return null;
  if (event.type === "tool_call_started" || event.type === "tool_call_finished") {
    return TOOL_PHASE[String(event.tool_name || "")] || null;
  }
  if (event.type === "waiting_confirmation") return "submitting";
  if (event.type === "final_answer" || event.type === "done") return "done";
  return null;
}

/**
 * 依据事件序列 + 运行态，推导每个相位的状态，供纵向相位轨点亮。
 * 规则：已出现过 tool_call_finished(completed) 的相位 => done；
 * 被拦截/驳回的相位 => blocked；当前正在进行的相位 => active。
 */
export function derivePhaseStates(events: SseEvent[], running: boolean): Record<PhaseId, PhaseStatus> {
  const order: PhaseId[] = ["reading", "matching", "policy", "submitting", "done"];
  const states: Record<PhaseId, PhaseStatus> = {
    reading: "pending",
    matching: "pending",
    policy: "pending",
    submitting: "pending",
    done: "pending"
  };
  let lastActive: PhaseId | null = null;
  let terminalDone = false;

  for (const event of events) {
    const phase = phaseOfEvent(event);
    if (!phase) continue;
    lastActive = phase;
    if (event.type === "tool_call_finished") {
      const status = String(event.status || "");
      const toolName = String(event.tool_name || "");
      if (toolName === "request_human_review" && status === "completed") {
        states[phase] = "review";
      } else if (status === "failed" || status === "blocked") {
        states[phase] = "blocked";
      } else if (status === "pending_confirmation") {
        states[phase] = "active";
      } else if (states[phase] !== "blocked") {
        states[phase] = "done";
      }
    } else if (event.type === "waiting_confirmation") {
      states[phase] = "active";
    } else if (event.type === "done") {
      const finalStatus = String(event.status || "");
      if (finalStatus === "needs_human_review") {
        states.policy = "review";
        states.done = "review";
      } else if (finalStatus === "blocked" || finalStatus === "failed") {
        states.done = "blocked";
      } else {
        states.done = "done";
      }
      terminalDone = true;
    } else if (states[phase] === "pending") {
      states[phase] = running ? "active" : "done";
    }
  }

  if (running && lastActive && !terminalDone) {
    // 已经推进到 lastActive，则它之前的相位一律视为已完成（除非被拦截）
    const idx = order.indexOf(lastActive);
    for (let i = 0; i < idx; i += 1) {
      if (states[order[i]] !== "blocked") states[order[i]] = "done";
    }
    if (states[lastActive] !== "blocked" && states[lastActive] !== "done") {
      states[lastActive] = "active";
    }
  }

  return states;
}

export function currentRoundEvents(events: SseEvent[]): SseEvent[] {
  const lastDividerIndex = events.reduce((latest, event, index) => (
    event.type === "round_divider" ? index : latest
  ), -1);
  return lastDividerIndex >= 0 ? events.slice(lastDividerIndex + 1) : events;
}

function firstToolCall(event: SseEvent) {
  const calls = event.tool_calls;
  if (Array.isArray(calls) && calls.length) return String(calls[0]);
  return "";
}

export function narrateAgentEvent(event: SseEvent): {title: string; detail?: string; tone: AgentTone; typed?: boolean} {
  if (event.type === "thinking_started") {
    return {title: "我正在分析这张票据，决定接下来做什么…", tone: "thinking"};
  }
  if (event.type === "thinking_done") {
    const label = toolLabel(firstToolCall(event));
    return {title: `我决定：接下来执行「${label}」`, tone: "thinking"};
  }
  if (event.type === "tool_call_started") {
    const toolName = String(event.tool_name || "");
    const displayName = typeof event.display_name === "string" && event.display_name.trim() ? event.display_name.trim() : toolLabel(toolName);
    return {title: TOOL_STARTED[toolName] || `我在执行「${displayName}」…`, tone: "acting"};
  }
  if (event.type === "tool_call_finished") {
    const status = String(event.status || "");
    const summary = typeof event.summary === "string" && event.summary.trim() ? event.summary.trim() : "";
    const displayName = typeof event.display_name === "string" && event.display_name.trim() ? event.display_name.trim() : toolLabel(event.tool_name);
    const failed = status === "failed" || status === "blocked";
    return {
      title: summary || `我已完成「${displayName}」`,
      detail: String(event.error || ""),
      tone: failed ? "failed" : status === "pending_confirmation" ? "blocked" : "done"
    };
  }
  if (event.type === "waiting_confirmation") {
    return {title: "这一步涉及真实提交，需要你点头确认才能继续", tone: "blocked"};
  }
  if (event.type === "final_answer") {
    const title = String(event.goal || event.public_rationale || "我已完成本轮判断");
    return {title, tone: "done", typed: true};
  }
  if (event.type === "budget_exceeded") {
    return {title: "这张票据比较复杂，我已经处理到能力上限，转人工看一下更稳妥", tone: "blocked"};
  }
  if (event.type === "fallback_to_rules") {
    return {title: String(event.message || "已切换稳定模式"), detail: String(event.reason || ""), tone: "blocked"};
  }
  if (event.type === "plan_ready") {
    return {title: String(event.goal || "我已准备好行动计划"), tone: "thinking"};
  }
  if (event.type === "round_divider") {
    return {title: `第 ${String(event.round || "")} 轮`, tone: "idle"};
  }
  if (event.type === "done") {
    return {title: `Agent 完成 · ${String(event.status || "completed")}`, tone: "done"};
  }
  if (event.type === "error") {
    return {title: "处理失败", detail: String(event.detail || ""), tone: "failed"};
  }
  if (event.type === "user_message") {
    return {title: String(event.message || "你发来了一条指令"), tone: "idle"};
  }
  return {title: String(event.type), tone: "idle"};
}

export function agentStatusFromEvent(event: SseEvent | undefined, running: boolean): AgentTone {
  if (running && !event) return "thinking";
  if (!event) return "idle";
  return narrateAgentEvent(event).tone;
}
