import {ApiError} from "./apiClient";

export type HumanizedError = {
  message: string;
  technicalDetail: string;
};

function redactSecrets(value: string) {
  return value
    .replace(/sk-[A-Za-z0-9_-]{6,}/g, "sk-***")
    .replace(/(api[_-]?key["':=\s]+)[A-Za-z0-9_-]{6,}/gi, "$1***");
}

function extractDetail(error: unknown) {
  if (error instanceof ApiError) {
    try {
      const parsed = JSON.parse(error.body) as {detail?: unknown; message?: unknown};
      const detail = parsed.detail ?? parsed.message;
      if (typeof detail === "string" && detail.trim()) return detail.trim();
    } catch {
      // Fall through to raw body.
    }
    return error.body || error.message;
  }
  if (error instanceof Error) return error.message;
  return String(error || "");
}

export function humanizeError(error: unknown): HumanizedError {
  const detail = redactSecrets(extractDetail(error));
  const lower = detail.toLowerCase();
  const status = error instanceof ApiError ? error.status : 0;

  if (
    lower.includes("playwright") ||
    lower.includes("asyncio") ||
    lower.includes("executable doesn't exist") ||
    lower.includes("browser")
  ) {
    return {
      message: "浏览器自动化环境未就绪，请先执行 playwright install chromium",
      technicalDetail: detail
    };
  }

  if (status === 401 || lower.includes("auth") || lower.includes("api key") || lower.includes("unauthorized")) {
    return {
      message: "AI 服务暂时不可用，请检查本机环境变量中的 API Key",
      technicalDetail: detail
    };
  }

  if (
    status === 404 ||
    status === 405 ||
    lower.includes("method not allowed") ||
    lower.includes("not found")
  ) {
    return {
      message: "请求的功能暂不可用",
      technicalDetail: detail
    };
  }

  if (lower.includes("failed to fetch") || lower.includes("network") || lower.includes("timeout")) {
    return {
      message: "网络连接异常，请稍后重试",
      technicalDetail: detail
    };
  }

  if (/[\u4e00-\u9fff]/.test(detail) && !detail.trim().startsWith("{")) {
    return {message: detail, technicalDetail: detail};
  }

  return {
    message: "请求处理失败，请稍后重试",
    technicalDetail: detail
  };
}
