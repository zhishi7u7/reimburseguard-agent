import {AlertTriangle, ArrowRight, ShieldAlert, ShieldCheck} from "lucide-react";
import type {DocumentRecord, HumanEdit, RiskCheck} from "../types";

function displayValue(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function deltaText(edit: HumanEdit) {
  if (edit.delta == null) return "内容变更";
  const value = Number(edit.delta);
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}`;
}

function levelLabel(level?: string) {
  if (level === "high") return "高风险";
  if (level === "medium") return "中风险";
  if (level === "low") return "低风险";
  return "待评估";
}

function severityLabel(severity: string) {
  if (severity === "high") return "高";
  if (severity === "medium") return "中";
  if (severity === "low") return "低";
  return "提示";
}

export function RiskPanel({document}: {document: DocumentRecord}) {
  const risk = document.risk_result || document.policy_result?.risk_result;
  const checks = risk?.checks || [];
  const triggered = risk?.triggered_checks?.length ? risk.triggered_checks : checks.filter((item) => item.status === "triggered");
  const edits = document.human_edits?.length ? document.human_edits : risk?.human_edits || [];
  const score = Math.max(0, Math.min(100, Number(document.risk_score ?? risk?.risk_score ?? risk?.score ?? 0)));
  const threshold = Number(risk?.threshold ?? 70);
  const level = risk?.risk_level || (score >= threshold ? "high" : score >= 40 ? "medium" : score >= 1 || risk ? "low" : undefined);
  const tone = level === "high" ? "high" : level === "medium" ? "medium" : "low";
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - score / 100);

  return (
    <section aria-label="风控面板" className="artifact-card risk-panel" role="region">
      <div className="section-head">
        <div>
          <h3>风控面板</h3>
          <p className="muted">规则、查重、抬头与人工改值统一量化，分项证据可追溯。</p>
        </div>
        <span className={`risk-level-badge risk-${tone}`}>{levelLabel(level)}</span>
      </div>

      {!risk || !Object.keys(risk).length ? (
        <div className="risk-empty">
          <ShieldCheck size={22} />
          <div>
            <strong>尚未生成风险画像</strong>
            <p className="muted">点击「重新校验」或让 Agent 处理后，将展示 0–100 风险分、检查项与对比证据。</p>
          </div>
        </div>
      ) : (
        <>
          <div className="risk-overview">
            <div className="risk-ring-wrap" role="img" aria-label={`风险分 ${score} 分，${levelLabel(level)}`}>
              <svg className="risk-ring" viewBox="0 0 100 100" aria-hidden="true">
                <circle className="risk-ring-track" cx="50" cy="50" r={radius} />
                <circle
                  className={`risk-ring-value risk-${tone}`}
                  cx="50"
                  cy="50"
                  r={radius}
                  strokeDasharray={circumference}
                  strokeDashoffset={dashOffset}
                  transform="rotate(-90 50 50)"
                />
              </svg>
              <div className="risk-ring-score">
                <strong>{score}</strong>
                <small>/ 100</small>
              </div>
            </div>
            <div className="risk-summary">
              <div className="risk-summary-line">
                {level === "high" ? <ShieldAlert size={18} /> : <ShieldCheck size={18} />}
                <strong>{levelLabel(level)}</strong>
                <span className="muted">阈值 ≥ {threshold} 必须人工复核</span>
              </div>
              <p>
                命中 <b>{triggered.length}</b> 项风险检查
                {risk.evaluated_at ? ` · 评估日期 ${risk.evaluated_at}` : ""}
                {risk.policy_version ? ` · 政策 v${risk.policy_version}` : ""}
              </p>
              <div className="risk-meter" aria-hidden="true">
                <span className={`risk-meter-fill risk-${tone}`} style={{width: `${score}%`}} />
              </div>
              <div className="risk-meter-labels">
                <span>0 低风险</span>
                <span>40 中风险</span>
                <span>70 高风险</span>
              </div>
            </div>
          </div>

          <div className="risk-checks">
            <h4>命中检查项</h4>
            {triggered.length === 0 ? (
              <div className="risk-pass-line">
                <ShieldCheck size={16} /> 未命中风险检查项，全部检查通过。
              </div>
            ) : (
              triggered.map((check: RiskCheck) => (
                <article className={`risk-check risk-check-${check.severity}`} key={check.key}>
                  <div className="risk-check-head">
                    <div>
                      <strong>{check.title}</strong>
                      <code>{check.key}</code>
                    </div>
                    <div className="actions">
                      {check.blocking && <span className="pill danger">拦截</span>}
                      <span className={`pill ${check.severity === "high" ? "danger" : check.severity === "medium" ? "warn" : ""}`}>
                        {severityLabel(check.severity)} · +{check.score ?? check.weight} 分
                      </span>
                    </div>
                  </div>
                  <p>{check.message}</p>
                  {(check.evidence || []).length > 0 && (
                    <div className="risk-evidence-list">
                      {check.evidence.map((item, index) => (
                        <div className="risk-evidence" key={`${check.key}-${item.field}-${index}`}>
                          <button
                            className="risk-evidence-field trace-link"
                            type="button"
                            title="点击在 OCR 原文中定位该字段"
                            onClick={() => window.dispatchEvent(new CustomEvent("rg-trace-field", {detail: item.field}))}
                          >
                            {item.field}
                          </button>
                          <span className="risk-evidence-value">当前 {displayValue(item.value)}</span>
                          <span className="risk-evidence-compare">对比 {displayValue(item.compared_to)}</span>
                          {item.expected !== undefined && item.expected !== null && (
                            <span className="risk-evidence-expected">期望 {displayValue(item.expected)}</span>
                          )}
                          {item.document_id && <span className="risk-evidence-expected">原件 {item.document_id}</span>}
                          <code>{item.rule_key}</code>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              ))
            )}
          </div>

          <div className="human-edit-diff">
            <h4>人工改值 diff</h4>
            {edits.length === 0 ? (
              <p className="muted">未检测到人工改值，当前字段与 AI 抽取快照一致。</p>
            ) : (
              <div className="edit-diff-list">
                {edits.map((edit) => (
                  <div className={`edit-diff-row edit-diff-${edit.risk_level}`} key={edit.field}>
                    <div className="edit-diff-label">
                      <AlertTriangle size={14} aria-hidden="true" />
                      <strong>{edit.label || edit.field}</strong>
                      <code>{edit.field}</code>
                    </div>
                    <div className="edit-diff-values">
                      <span className="edit-before">{displayValue(edit.before)}</span>
                      <ArrowRight size={14} aria-hidden="true" />
                      <span className="edit-after">{displayValue(edit.after)}</span>
                      <span className={`pill ${edit.risk_level === "high" ? "danger" : edit.risk_level === "medium" ? "warn" : ""}`}>
                        {edit.risk_level === "high" ? "高风险改值" : edit.risk_level === "medium" ? "中风险改值" : "低风险改值"} · {deltaText(edit)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
