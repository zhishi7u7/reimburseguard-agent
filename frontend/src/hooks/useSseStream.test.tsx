import {renderHook, act} from "@testing-library/react";
import {useSseStream} from "./useSseStream";

function streamFrom(chunks: string[]) {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    }
  });
}

test("streams server-sent event payloads and marks completion", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      body: streamFrom([
        'data: {"type":"run_started","run_id":"r1"}\n\n',
        'data: {"type":"done","status":"waiting_confirmation"}\n\n'
      ])
    }))
  );
  const {result} = renderHook(() => useSseStream());

  await act(async () => {
    await result.current.start("/api/documents/doc-1/agent-run-stream");
  });

  expect(result.current.events.map((event) => event.type)).toEqual(["run_started", "done"]);
  expect(result.current.running).toBe(false);
});

test("invokes the onEvent callback for every parsed event", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      body: streamFrom([
        'data: {"type":"run_started","run_id":"r1"}\n\n',
        'data: {"type":"tool_call_finished","tool_name":"match_transaction","status":"completed"}\n\n',
        'data: {"type":"done","status":"completed"}\n\n'
      ])
    }))
  );
  const seen: string[] = [];
  const {result} = renderHook(() => useSseStream());

  await act(async () => {
    await result.current.start("/api/documents/doc-1/agent-run-stream", {
      onEvent: (event) => seen.push(event.type)
    });
  });

  expect(seen).toEqual(["run_started", "tool_call_finished", "done"]);
});

test("posts a JSON body when starting a stream with a user message", async () => {
  const fetchMock = vi.fn(async () => ({
    ok: true,
    body: streamFrom(['data: {"type":"done","status":"completed"}\n\n'])
  }));
  vi.stubGlobal("fetch", fetchMock);
  const {result} = renderHook(() => useSseStream());

  await act(async () => {
    await result.current.start("/api/documents/doc-1/agent-run-stream", {
      body: {message: "请重点核对金额"}
    });
  });

  expect(fetchMock).toHaveBeenCalledWith(
    "/api/documents/doc-1/agent-run-stream",
    expect.objectContaining({
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({message: "请重点核对金额"})
    })
  );
});

test("keeps error events visible instead of clearing state", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      body: streamFrom(['data: {"type":"error","detail":"failed"}\n\n'])
    }))
  );
  const {result} = renderHook(() => useSseStream());

  await act(async () => {
    await result.current.start("/api/documents/doc-1/agent-run-stream");
  });

  expect(result.current.error).toBe("failed");
  expect(result.current.events[0].type).toBe("error");
});
