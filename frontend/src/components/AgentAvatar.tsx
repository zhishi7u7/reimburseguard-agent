import {Bot, CheckCircle2, CircleAlert, Sparkles} from "lucide-react";
import type {AgentTone} from "../lib/agentNarration";

const STATUS_TEXT: Record<AgentTone, string> = {
  idle: "待命",
  thinking: "思考中",
  acting: "执行中",
  done: "已完成",
  blocked: "待确认",
  failed: "需处理"
};

type Props = {
  status?: AgentTone;
  label?: string;
  compact?: boolean;
};

export function AgentAvatar({status = "idle", label = "DeepSeek Agent", compact = false}: Props) {
  const Icon = status === "done" ? CheckCircle2 : status === "blocked" || status === "failed" ? CircleAlert : status === "thinking" ? Sparkles : Bot;
  return (
    <span
      className={`agent-avatar agent-avatar-${status} ${compact ? "agent-avatar-compact" : ""}`}
      role="img"
      aria-label={label}
    >
      <span className="agent-avatar-core">
        <Icon size={compact ? 16 : 22} aria-hidden="true" />
      </span>
      {!compact && <span className="agent-avatar-label">{STATUS_TEXT[status]}</span>}
    </span>
  );
}
