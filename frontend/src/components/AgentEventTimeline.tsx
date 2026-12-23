import {useEffect, useRef} from "react";
import type {SseEvent} from "../types";
import {narrateAgentEvent} from "../lib/agentNarration";
import {useTypewriter} from "../hooks/useTypewriter";
import {DetailDisclosure} from "./DetailDisclosure";

function redactDetail(value: unknown) {
  const raw = String(value || "");
  const hidden = raw
    .replace(/sk-[A-Za-z0-9_-]{8,}/g, "[已脱敏]")
    .replace(/\*{2,}[A-Za-z0-9]{2,}/g, "[已脱敏]")
    .replace(/api[_\s-]*key\s*[:=]\s*[A-Za-z0-9_\-*.]+/gi, "api key: [已脱敏]");
  if (/authentication|unauthorized|api key|401/i.test(hidden)) {
    return "AI 服务鉴权失败，敏感信息已脱敏。";
  }
  return hidden;
}

function eventSummary(event: SseEvent) {
  if (typeof event.message === "string" && event.message.trim()) return event.message;
  if (typeof event.goal === "string" && event.goal.trim()) return event.goal;
  if (typeof event.status === "string" && event.status.trim()) return event.status;
  return "";
}

function eventDetail(event: SseEvent) {
  const detail = event.reason || event.detail || "";
  return detail ? redactDetail(detail) : "";
}

function EventRow({event, index}: {event: SseEvent; index: number}) {
  if (event.type === "round_divider") {
    return (
      <li className="event-round-divider" style={{animationDelay: `${Math.min(index * 24, 160)}ms`}}>
        <span>第 {String(event.round || "")} 轮</span>
      </li>
    );
  }
  if (event.type === "user_message") {
    return (
      <li className="event-user-row" style={{animationDelay: `${Math.min(index * 24, 160)}ms`}}>
        <span className="event-user-bubble">{String(event.message || "")}</span>
      </li>
    );
  }
  const narration = narrateAgentEvent(event);
  const typedTitle = useTypewriter(narration.typed ? narration.title : "", 14);
  const title = narration.typed ? typedTitle || " " : narration.title;
  const detail = narration.detail || eventDetail(event);
  const summary = eventSummary(event);
  return (
    <li className={`event-row event-row-${narration.tone}`} style={{animationDelay: `${Math.min(index * 24, 160)}ms`}}>
      <strong>{title}</strong>
      {!narration.typed && summary && summary !== narration.title && <small>{summary}</small>}
      <DetailDisclosure detail={detail ? redactDetail(detail) : ""} />
    </li>
  );
}

export function AgentEventTimeline({events, running = false}: {events: SseEvent[]; running?: boolean}) {
  const listRef = useRef<HTMLOListElement | null>(null);
  const endRef = useRef<HTMLLIElement | null>(null);
  const stickToBottomRef = useRef(true);

  const updateStickiness = () => {
    const node = listRef.current;
    if (!node) return;
    const distanceToBottom = node.scrollHeight - node.scrollTop - node.clientHeight;
    stickToBottomRef.current = distanceToBottom < 80;
  };

  useEffect(() => {
    if (stickToBottomRef.current) {
      endRef.current?.scrollIntoView?.({block: "end", behavior: "smooth"});
    }
  }, [events.length]);

  if (!events.length && running) {
    return (
      <div className="agent-thinking-skeleton" role="status">
        <span aria-hidden="true"><i></i><i></i><i></i></span>
        <strong>Agent 正在理解 OCR 文本里的票据字段…</strong>
      </div>
    );
  }
  if (!events.length) return null;
  return (
    <ol aria-label="Agent 事件列表" className="event-list" onScroll={updateStickiness} ref={listRef}>
      {events.map((event, index) => <EventRow event={event} index={index} key={`${event.type}-${index}`} />)}
      <li aria-hidden="true" className="event-scroll-anchor" ref={endRef} />
    </ol>
  );
}
