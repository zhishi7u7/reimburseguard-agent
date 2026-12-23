import {useState} from "react";
import {ShieldCheck} from "lucide-react";
import {Button} from "./Button";
import {StatusBadge} from "./StatusBadge";

type Props = {
  open: boolean;
  title: string;
  description: string;
  confirming?: boolean;
  rejecting?: boolean;
  riskLevel?: string;
  snapshot?: Array<[string, string]>;
  plan?: string[];
  onCancel(): void;
  onConfirm(): void;
  onReject?(reason: string): void;
};

export function ConfirmDialog({
  open,
  title,
  description,
  confirming,
  rejecting,
  riskLevel,
  snapshot,
  plan,
  onCancel,
  onConfirm,
  onReject
}: Props) {
  const [showReject, setShowReject] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) return null;

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="dialog" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
        <div className="agent-title">
          <ShieldCheck size={26} aria-hidden="true" color="var(--agent-blocked)" />
          <h2 id="confirm-title">{title}</h2>
          {riskLevel && <StatusBadge value={riskLevel} />}
        </div>
        <p>{description}</p>

        {snapshot && snapshot.length > 0 && (
          <div className="dialog-snapshot">
            <dl>
              {snapshot.map(([label, value]) => (
                <div key={label} style={{display: "contents"}}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        {plan && plan.length > 0 && (
          <div>
            <strong>Agent 行动计划</strong>
            <ol className="dialog-plan">
              {plan.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ol>
          </div>
        )}

        {showReject && (
          <div className="dialog-reject">
            <label className="muted" htmlFor="reject-reason">驳回原因（可选）</label>
            <textarea
              id="reject-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="例如：金额与实际不符，请先修正"
            />
          </div>
        )}

        <div className="dialog-actions">
          <Button variant="ghost" onClick={onCancel}>
            稍后再说
          </Button>
          {onReject && !showReject && (
            <Button variant="ghost" onClick={() => setShowReject(true)}>
              驳回并说明
            </Button>
          )}
          {onReject && showReject ? (
            <Button variant="danger" loading={rejecting} onClick={() => onReject(reason.trim())}>
              确认驳回
            </Button>
          ) : (
            <Button variant="secondary" onClick={onConfirm} loading={confirming}>
              批准提交
            </Button>
          )}
        </div>
      </section>
    </div>
  );
}
