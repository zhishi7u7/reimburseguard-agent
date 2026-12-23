import {renderHook, act} from "@testing-library/react";
import {useTypewriter} from "./useTypewriter";

test("reveals text progressively while keeping the final message intact", () => {
  vi.useFakeTimers();
  const {result, rerender} = renderHook(({text}) => useTypewriter(text, 12), {
    initialProps: {text: "我已完成政策校验"}
  });

  expect(result.current.length).toBeLessThan("我已完成政策校验".length);

  act(() => {
    vi.runAllTimers();
  });
  expect(result.current).toBe("我已完成政策校验");

  rerender({text: "等待确认"});
  act(() => {
    vi.runAllTimers();
  });
  expect(result.current).toBe("等待确认");
  vi.useRealTimers();
});
