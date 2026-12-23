import {Check, Loader2, UserRoundCheck} from "lucide-react";
import {AGENT_PHASES, derivePhaseStates, type PhaseStatus} from "../lib/agentNarration";
import type {SseEvent} from "../types";

function dotContent(status: PhaseStatus, index: number) {
  if (status === "done") return <Check size={16} aria-hidden="true" />;
  if (status === "active") return <Loader2 className="spin" size={16} aria-hidden="true" />;
  if (status === "review") return <UserRoundCheck size={16} aria-hidden="true" />;
  if (status === "blocked") return "!";
  return index + 1;
}

function statusLabel(status: PhaseStatus) {
  if (status === "review") return "需人工复核";
  if (status === "active") return "进行中";
  if (status === "done") return "已完成";
  if (status === "blocked") return "已阻断";
  return "待处理";
}

export function AgentPhaseRail({events, running}: {events: SseEvent[]; running: boolean}) {
  const states = derivePhaseStates(events, running);
  return (
    <ol className="phase-rail" aria-label="Agent 处理相位">
      {AGENT_PHASES.map((phase, index) => {
        const status = states[phase.id];
        return (
          <li
            aria-label={`${phase.label}：${statusLabel(status)}`}
            className={`phase-node phase-node-${status}`}
            key={phase.id}
          >
            <span className="phase-dot" aria-hidden="true">{dotContent(status, index)}</span>
            <span className="phase-body">
              <strong>{phase.label}</strong>
              <small>{phase.hint}</small>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
