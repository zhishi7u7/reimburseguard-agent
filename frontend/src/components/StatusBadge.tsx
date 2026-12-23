const LABELS: Record<string, string> = {
  uploaded: "待理解",
  ready: "待处理",
  submitted: "已提交",
  needs_review: "需复核",
  duplicate: "疑似重复",
  pass: "通过",
  warning: "警告",
  blocked: "拦截",
  unchecked: "未校验",
  extracted: "已抽取",
  auto_ready: "可自动化",
  needs_human_review: "需人工",
  review: "需人工",
  waiting_confirmation: "待确认",
  completed: "已完成",
  failed: "失败",
  confirmed_test_mode: "测试确认",
  abandoned: "已放弃"
};

export function StatusBadge({value}: {value?: string | null}) {
  const key = value || "unchecked";
  return <span className={`status status-${key}`}>{LABELS[key] || key}</span>;
}
