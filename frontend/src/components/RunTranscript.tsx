import type {ReactNode} from "react";
import {Play} from "lucide-react";
import {AgentAvatar} from "./AgentAvatar";
import {AgentEventTimeline} from "./AgentEventTimeline";
import {AgentPhaseRail} from "./AgentPhaseRail";
import {Button} from "./Button";
import {StatusBadge} from "./StatusBadge";
import type {AgentTone} from "../lib/agentNarration";
import type {AgentConfig, AgentRun, SseEvent} from "../types";

type Props = {
  events: SseEvent[];
  phaseEvents?: SseEvent[];
  running: boolean;
  agentStatus: AgentTone;
  hasStarted: boolean;
  onRun(): void;
  config?: AgentConfig;
  latestRun?: AgentRun;
  approvalNode?: ReactNode;
  commandBar?: ReactNode;
};

export function RunTranscript({
  events,
  phaseEvents,
  running,
  agentStatus,
  hasStarted,
  onRun,
  config,
  latestRun,
  approvalNode,
  commandBar
}: Props) {
  const modelLine = config?.enabled
    ? `${config.config.model} · thinking ${config.config.thinking} · ${config.config.reasoning_effort}`
    : "未启用真实 DeepSeek Agent，已进入稳定模式";

  return (
    <section className="panel agent-console" aria-label="Agent 运行轨迹">
      <div className="section-head">
        <div className="agent-title">
          <AgentAvatar status={agentStatus} label={`智票风控 Agent ${running ? "正在处理" : "待命"}`} />
          <div>
            <h2>智票风控 Agent 工作台</h2>
            <p className="muted">{modelLine}</p>
          </div>
        </div>
        <div className="actions">
          {running && <span className="run-state-chip is-running">运行中…</span>}
          <Button icon={<Play size={16} />} loading={running} onClick={() => onRun()}>
            {hasStarted ? "重新让 Agent 处理" : "让 Agent 处理这张票据"}
          </Button>
        </div>
      </div>

      <div className="run-launch">
        {!hasStarted && !running && (
          <p className="run-hint">
            点一次「让 Agent 处理」，它会自主完成识别、匹配、政策校验，只在需要提交时停下来请你确认。
          </p>
        )}
        <AgentPhaseRail events={phaseEvents || events} running={running} />
      </div>

      {latestRun && (
        <div className="agent-summary">
          <StatusBadge value={latestRun.risk_level} />
          <strong>{latestRun.goal}</strong>
          {latestRun.public_rationale && <p>{latestRun.public_rationale}</p>}
          <ul>
            {latestRun.observations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {approvalNode}

      <AgentEventTimeline events={events} running={running} />

      {commandBar}
    </section>
  );
}
