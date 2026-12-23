import {useCallback, useRef, useState} from "react";
import type {SseEvent} from "../types";

function parseEvent(raw: string): SseEvent | null {
  const lines = raw
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.startsWith("data:"));
  if (!lines.length) return null;
  const data = lines.map((line) => line.slice(5).trim()).join("\n");
  if (!data) return null;
  return JSON.parse(data) as SseEvent;
}

type StreamStartOptions = {
  onEvent?: (event: SseEvent) => void;
  body?: Record<string, unknown>;
};

export function useSseStream() {
  const [events, setEvents] = useState<SseEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const reset = useCallback(() => {
    setEvents([]);
    setError("");
  }, []);

  const cancel = useCallback(() => {
    abortRef.current?.abort();
    setRunning(false);
  }, []);

  const start = useCallback(
    async (url: string, options?: StreamStartOptions) => {
      reset();
      setRunning(true);
      const controller = new AbortController();
      abortRef.current = controller;
      const emit = (event: SseEvent) => {
        setEvents((current) => [...current, event]);
        if (event.type === "error") {
          setError(String(event.detail || "Agent 流式执行失败"));
        }
        options?.onEvent?.(event);
      };
      try {
        const init: RequestInit = {method: "POST", signal: controller.signal};
        if (options?.body) {
          init.headers = {"Content-Type": "application/json"};
          init.body = JSON.stringify(options.body);
        }
        const response = await fetch(url, init);
        if (!response.ok || !response.body) {
          throw new Error(await response.text());
        }
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const {done, value} = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, {stream: true});
          const parts = buffer.split("\n\n");
          buffer = parts.pop() || "";
          for (const part of parts) {
            const event = parseEvent(part);
            if (!event) continue;
            emit(event);
          }
        }
        if (buffer.trim()) {
          const event = parseEvent(buffer);
          if (event) emit(event);
        }
      } catch (exc) {
        if ((exc as Error).name !== "AbortError") {
          setError((exc as Error).message || "Agent 流式执行失败");
        }
      } finally {
        setRunning(false);
      }
    },
    [reset]
  );

  return {events, running, error, start, cancel, reset};
}
