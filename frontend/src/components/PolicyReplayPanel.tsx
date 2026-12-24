import {useEffect, useState} from "react";
import {useMutation} from "@tanstack/react-query";
import {ArrowRight, GitCompareArrows, Play} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {PolicyRecord, PolicyReplayResult} from "../types";
import {Button} from "./Button";
import {GlassSelect} from "./GlassSelect";
import {StatusBadge} from "./StatusBadge";
import {useToast} from "./ToastProvider";

function formatValue(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function PolicyReplayPanel({policies}: {policies: PolicyRecord[]}) {
  const toast = useToast();
  const active = policies.find((item) => item.status === "active");
  const [baseId, setBaseId] = useState(active?.id || policies[0]?.id || "");
  const [targetId, setTargetId] = useState("");
  const [scope, setScope] = useState<"eval_cases" | "documents">("eval_cases");
  const [result, setResult] = useState<PolicyReplayResult | null>(null);

  useEffect(() => {
    if (!baseId && policies.length) setBaseId((active || policies[0]).id);
    if (!targetId) {
      const candidate = policies.find((item) => item.id !== (active?.id || policies[0]?.id));
      setTargetId(candidate?.id || active?.id || policies[0]?.id || "");
    }
  }, [policies, active, baseId, targetId]);

  const replayMutation = useMutation({
    mutationFn: () => api.policyReplay({base_policy_id: baseId, target_policy_id: targetId, scope}),
    onSuccess: (data) => {
      setResult(data);
      toast.success(`重放完成：${data.total} 条中 ${data.changed_count} 条结果变化`);
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  return (
    <section className="panel policy-replay-panel" aria-label="政策版本对比与影响重放">
      <div className="section-head">
        <div>
          <p className="eyebrow">Version Diff & Replay</p>
          <h2>版本对比与批量重放</h2>
          <p className="muted">对比两个政策版本的规则差异，并在 30 条合成用例或当前票据库上重放，评估变更影响面。</p>
        </div>
        <Button
          variant="primary"
          icon={<Play size={15} />}
          disabled={!baseId || !targetId}
          loading={replayMutation.isPending}
          onClick={() => replayMutation.mutate()}
        >
          开始对比重放
        </Button>
      </div>
      <div className="replay-controls">
        <label className="field">
          <span>基准版本（旧）</span>
          <GlassSelect
            ariaLabel="基准政策版本"
            value={baseId}
            onChange={setBaseId}
            options={policies.map((policy) => ({value: policy.id, label: `${policy.name} · v${policy.version} · ${policy.status}`}))}
          />
        </label>
        <label className="field">
          <span>目标版本（新）</span>
          <GlassSelect
            ariaLabel="目标政策版本"
            value={targetId}
            onChange={setTargetId}
            options={policies.map((policy) => ({value: policy.id, label: `${policy.name} · v${policy.version} · ${policy.status}`}))}
          />
        </label>
        <label className="field">
          <span>重放数据集</span>
          <GlassSelect
            ariaLabel="重放数据集"
            value={scope}
            onChange={(value) => setScope(value as "eval_cases" | "documents")}
            options={[
              {value: "eval_cases", label: "30 条合成评测用例"},
              {value: "documents", label: "当前票据库"}
            ]}
          />
        </label>
      </div>

      {result && (
        <div className="replay-result">
          <div className="replay-summary">
            <div><small>重放样本</small><strong>{result.total}</strong></div>
            <div><small>结果变化</small><strong>{result.changed_count}</strong></div>
            <div><small>保持不变</small><strong>{result.unchanged_count}</strong></div>
            <div><small>新增 / 删除 / 修改规则</small><strong>{result.diff.added.length} / {result.diff.removed.length} / {result.diff.changed.length}</strong></div>
          </div>
          {Object.keys(result.transitions).length > 0 && (
            <div className="replay-transitions">
              {Object.entries(result.transitions).map(([key, count]) => (
                <span className="pill warn" key={key}>{key} · {count} 条</span>
              ))}
            </div>
          )}
          <div className="replay-grid">
            <div>
              <h3><GitCompareArrows size={16} /> 规则差异</h3>
              {result.diff.added.map((rule) => (
                <article className="replay-diff-row replay-added" key={`add-${rule.rule_key}`}>
                  <span className="pill ok">新增</span>
                  <div><strong>{rule.rule_key}</strong><small>{rule.clause_ref} · {rule.message_template}</small></div>
                </article>
              ))}
              {result.diff.removed.map((rule) => (
                <article className="replay-diff-row replay-removed" key={`del-${rule.rule_key}`}>
                  <span className="pill danger">删除</span>
                  <div><strong>{rule.rule_key}</strong><small>{rule.clause_ref} · {rule.message_template}</small></div>
                </article>
              ))}
              {result.diff.changed.map((item) => (
                <article className="replay-diff-row replay-changed" key={`chg-${item.rule_key}`}>
                  <span className="pill warn">修改</span>
                  <div>
                    <strong>{item.rule_key}</strong>
                    {Object.entries(item.changes).map(([field, change]) => (
                      <small key={field}>{field}: {formatValue(change.before)} <ArrowRight size={11} /> {formatValue(change.after)}</small>
                    ))}
                  </div>
                </article>
              ))}
              {!result.diff.added.length && !result.diff.removed.length && !result.diff.changed.length && (
                <p className="muted">两个版本规则完全一致。</p>
              )}
            </div>
            <div>
              <h3>受影响样本</h3>
              {result.changed_cases.length === 0 && <p className="muted">没有样本的决策或命中规则发生变化。</p>}
              {result.changed_cases.slice(0, 20).map((item) => (
                <article className="replay-case" key={item.id}>
                  <div>
                    <strong>{item.id}</strong>
                    <small>{item.label}</small>
                  </div>
                  <div className="replay-case-status">
                    <StatusBadge value={item.before_status} />
                    <ArrowRight size={13} />
                    <StatusBadge value={item.after_status} />
                  </div>
                  <small className="muted">旧规则：{item.before_rules.join("、") || "—"} → 新规则：{item.after_rules.join("、") || "—"}</small>
                </article>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
