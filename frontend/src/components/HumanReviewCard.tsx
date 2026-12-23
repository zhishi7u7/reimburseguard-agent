import {AlertTriangle, CheckCircle2, ExternalLink, LocateFixed, RefreshCw, XCircle} from "lucide-react";
import type {ReactNode} from "react";
import type {DocumentRecord} from "../types";

function unique(items: string[]) {
  return Array.from(new Set(items.filter((item) => item.trim())));
}

function reviewReasons(document: DocumentRecord) {
  const policy = document.policy_result || {};
  return unique([
    ...(document.validation.errors || []),
    ...(policy.blockers || []),
    ...(policy.warnings || []),
    ...(document.low_confidence_fields || []).map((field) => `低置信度字段：${field}`),
    ...(document.validation.warnings || [])
  ]);
}

const FIELD_LABELS: Record<string, string> = {
  document_type: "票据类型",
  seller_name: "销售方/商户",
  invoice_code: "发票代码",
  invoice_number: "发票号码",
  issue_date: "日期",
  buyer_name: "购买方",
  buyer_tax_id: "税号",
  subtotal_amount: "金额",
  tax_amount: "税额",
  total_amount: "总金额",
  category: "消费类别",
  payment_method: "支付方式"
};

type Props = {
  document: DocumentRecord;
  onFocusField?(field: string): void;
  onConfirmNotDuplicate?(): void;
  onRecheckPolicy?(): void;
  onEscalatePolicy?(): void;
  onExplainException?(): void;
  onAbandon?(): void;
};

function ReviewBlock({
  title,
  children,
  actions
}: {
  title: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="review-block">
      <h4>{title}</h4>
      <div>{children}</div>
      {actions && <div className="review-actions">{actions}</div>}
    </div>
  );
}

function fieldFromReason(reason: string) {
  if (/发票号码|发票号/.test(reason)) return "invoice_number";
  if (/发票代码/.test(reason)) return "invoice_code";
  if (/日期|开票/.test(reason)) return "issue_date";
  if (/总金额|价税合计|合计/.test(reason)) return "total_amount";
  if (/金额/.test(reason)) return "subtotal_amount";
  if (/税额/.test(reason)) return "tax_amount";
  if (/销售方|商户/.test(reason)) return "seller_name";
  if (/购买方/.test(reason)) return "buyer_name";
  if (/税号|纳税人/.test(reason)) return "buyer_tax_id";
  if (/类别|分类/.test(reason)) return "category";
  return "";
}

export function HumanReviewCard({
  document,
  onFocusField,
  onConfirmNotDuplicate,
  onRecheckPolicy,
  onEscalatePolicy,
  onExplainException,
  onAbandon
}: Props) {
  const reasons = reviewReasons(document);
  const lowFields = document.low_confidence_fields || [];
  const policy = document.policy_result || {};
  const policyItems = [...(policy.blockers || []), ...(policy.warnings || [])];
  const needsCardMatch = policyItems.some((item) => item.includes("企业卡核销需匹配"));
  const needsPaymentInfo = policyItems.some((item) => item.includes("个人垫付需填写"));
  return (
    <section className="human-review-card" aria-label="人工复核提醒">
      <div className="human-review-head">
        <span className="human-review-icon" aria-hidden="true">
          <AlertTriangle size={20} />
        </span>
        <div>
          <h3>需要人工复核</h3>
          <p>Agent 已停止自动推进，请先确认风险点再交回处理。</p>
        </div>
      </div>
      {document.duplicate_of && (
        <ReviewBlock
          title="疑似重复票据"
          actions={
            <>
              <a className="btn btn-ghost" href={`/documents/${document.duplicate_of}`} target="_blank" rel="noreferrer">
                <ExternalLink size={14} /> 查看原记录
              </a>
              <button className="btn btn-secondary" type="button" onClick={onConfirmNotDuplicate}>
                <CheckCircle2 size={14} /> 确认非重复继续
              </button>
              <button className="btn btn-ghost" type="button" onClick={onAbandon}>
                <XCircle size={14} /> 放弃本张
              </button>
            </>
          }
        >
          <p>系统检测到已存在记录 {document.duplicate_of}，请确认是否为同一张票据重复报销。</p>
        </ReviewBlock>
      )}
      {lowFields.length > 0 && (
        <ReviewBlock title="低置信度字段">
          <ul>
            {lowFields.map((field) => {
              const label = FIELD_LABELS[field] || field;
              return (
                <li key={field}>
                  <span>{label} 需要对照原件核对</span>
                  <button className="btn btn-ghost btn-inline" type="button" onClick={() => onFocusField?.(field)}>
                    <LocateFixed size={14} /> 定位到{label}
                  </button>
                </li>
              );
            })}
          </ul>
        </ReviewBlock>
      )}
      {policyItems.length > 0 && (
        <ReviewBlock
          title="政策风险"
          actions={
            <>
              <button className="btn btn-secondary" type="button" onClick={onRecheckPolicy}>
                <RefreshCw size={14} /> 重新校验
              </button>
              <button className="btn btn-ghost" type="button" onClick={onEscalatePolicy}>
                <ExternalLink size={14} /> 转交审批
              </button>
              <button className="btn btn-ghost" type="button" onClick={onExplainException}>
                <CheckCircle2 size={14} /> 说明例外原因
              </button>
            </>
          }
        >
          {needsCardMatch && <p>当前为企业卡核销模式，需要先匹配到企业卡交易流水；可重新匹配，或切换为个人垫付并补齐收款信息。</p>}
          {needsPaymentInfo && <p>当前为个人垫付模式，需要在右侧填写报销人姓名、收款账户号和开户行/渠道。</p>}
          <ul>
            {policyItems.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </ReviewBlock>
      )}
      {(document.validation.errors || []).length > 0 && (
        <ReviewBlock title="校验错误">
          <ul>
            {document.validation.errors.map((reason) => {
              const field = fieldFromReason(reason);
              const label = field ? FIELD_LABELS[field] || field : "";
              return (
                <li key={reason}>
                  <span>{reason}</span>
                  {field && (
                    <button className="btn btn-ghost btn-inline" type="button" onClick={() => onFocusField?.(field)}>
                      <LocateFixed size={14} /> 定位到{label}字段
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </ReviewBlock>
      )}
      {!document.duplicate_of && !lowFields.length && !policyItems.length && !document.validation.errors.length && (
        <ul>
          {(reasons.length ? reasons : ["存在不确定字段或政策提醒"]).map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      )}
      <p className="human-review-next">建议动作：在右侧修正字段，点击“保存并让 Agent 重新评估”。</p>
    </section>
  );
}
