import {ShieldAlert} from "lucide-react";
import {Button} from "./Button";
import type {DocumentRecord} from "../types";

type Props = {
  document: DocumentRecord;
  approving?: boolean;
  onApprove(): void;
  onReject(): void;
};

export function ApprovalCard({document, approving, onApprove, onReject}: Props) {
  const fields = document.fields;
  const snapshot: Array<[string, string]> = [
    ["商户", fields.seller_name || "—"],
    ["总金额", fields.total_amount != null ? String(fields.total_amount) : "—"],
    ["消费类别", fields.category || "—"],
    ["发票号码", fields.invoice_number || "—"]
  ];
  return (
    <section className="approval-card" role="alert" aria-label="Agent 请求人工确认">
      <div className="approval-card-head">
        <ShieldAlert size={22} aria-hidden="true" color="var(--agent-blocked)" />
        <strong>我准备提交这张报销单，请你确认</strong>
      </div>
      <p className="muted">这是不可逆的高影响动作：我会打开浏览器填写并提交网页报销表单。请核对以下关键信息。</p>
      <div className="approval-snapshot">
        {snapshot.map(([label, value]) => (
          <span key={label}>
            <small>{label}</small>
            <strong>{value}</strong>
          </span>
        ))}
      </div>
      <div className="approval-actions">
        <Button loading={approving} onClick={onApprove}>批准提交</Button>
        <Button variant="ghost" onClick={onReject}>驳回并说明</Button>
      </div>
    </section>
  );
}
