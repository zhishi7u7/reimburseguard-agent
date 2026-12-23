import {ApiError} from "./apiClient";
import {humanizeError} from "./humanizeError";

test("maps raw api json detail to friendly copy without exposing json", () => {
  const result = humanizeError(new ApiError(405, '{"detail":"Method Not Allowed"}'));

  expect(result.message).toBe("请求的功能暂不可用");
  expect(result.technicalDetail).toContain("Method Not Allowed");
  expect(result.message).not.toContain("{");
  expect(result.message).not.toContain("detail");
});

test("maps playwright and auth failures to safe chinese messages", () => {
  const playwright = humanizeError(
    new ApiError(500, '{"detail":"using Playwright Sync inside the asyncio loop"}')
  );
  const auth = humanizeError(new ApiError(401, '{"detail":"Authentication Fails, key sk-abc"}'));

  expect(playwright.message).toBe("浏览器自动化环境未就绪，请先执行 playwright install chromium");
  expect(playwright.technicalDetail).toContain("Playwright Sync");
  expect(auth.message).toBe("AI 服务暂时不可用，请检查本机环境变量中的 API Key");
  expect(auth.message).not.toContain("sk-abc");
});

test("maps network style errors to friendly retry copy", () => {
  const result = humanizeError(new TypeError("Failed to fetch"));

  expect(result.message).toBe("网络连接异常，请稍后重试");
  expect(result.technicalDetail).toContain("Failed to fetch");
});
