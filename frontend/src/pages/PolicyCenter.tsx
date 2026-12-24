import {useEffect, useMemo, useState} from "react";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Archive, CheckCircle2, Copy, FlaskConical, Pencil, Play, Plus, Power, RefreshCw, Save, ShieldCheck, Trash2, X} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {DocumentRecord, PolicyRecord, PolicyResult, PolicyRule} from "../types";
import {Button} from "../components/Button";
import {EmptyState} from "../components/EmptyState";
import {GlassSelect} from "../components/GlassSelect";
import {PolicyDraftPanel} from "../components/PolicyDraftPanel";
import {PolicyReplayPanel} from "../components/PolicyReplayPanel";
import {Skeleton} from "../components/Skeleton";
import {StatusBadge} from "../components/StatusBadge";
import {useToast} from "../components/ToastProvider";

const RULE_TYPES: Array<[string, string]> = [
  ["amount_limit", "amount_limit · 金额上限（按次/晚/天/人）"],
  ["category_threshold", "category_threshold · 类别阈值"],
  ["require_approval_over", "require_approval_over · 超额需审批"],
  ["submission_window_days", "submission_window_days · 提交时限"],
  ["duplicate_policy", "duplicate_policy · 重复票据"],
  ["allowed_categories", "allowed_categories · 允许类别"],
  ["risk_threshold", "risk_threshold · 风险分阈值"]
];

const EFFECTS: Array<[string, string]> = [
  ["block", "block · 拦截"],
  ["warn", "warn · 提醒"],
  ["require_approval", "require_approval · 需审批"]
];

type RuleEditorState = {
  mode: "create" | "edit";
  ruleId?: string;
  rule_key: string;
  type: string;
  effect: string;
  priority: string;
  clause_ref: string;
  message_template: string;
  scopeText: string;
  conditionText: string;
  enabled: boolean;
};

type CreatePolicyState = {
  name: string;
  version: string;
  effective_from: string;
  effective_to: string;
  notes: string;
  rules: Array<Record<string, unknown>>;
};

function emptyRule(): RuleEditorState {
  return {
    mode: "create",
    rule_key: "",
    type: "category_threshold",
    effect: "warn",
    priority: "50",
    clause_ref: "",
    message_template: "",
    scopeText: '{\n  "category": "餐饮"\n}',
    conditionText: '{\n  "threshold": 300\n}',
    enabled: true
  };
}

function bumpVersion(version: string) {
  const parts = version.split(".");
  const last = Number(parts[parts.length - 1]);
  if (!Number.isFinite(last)) return `${version}.1`;
  parts[parts.length - 1] = String(last + 1);
  return parts.join(".");
}

function statusLabel(status: string) {
  if (status === "active") return "生效中";
  if (status === "draft") return "草稿";
  if (status === "archived") return "已归档";
  return status;
}

function effectLabel(effect: string) {
  if (effect === "block") return "拦截";
  if (effect === "warn") return "提醒";
  if (effect === "require_approval") return "需审批";
  return effect;
}

function displayValue(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function SampleField() {
  return (
    <div className="policy-hint">
      <ShieldCheck size={16} />
      <span>试算只读取规则引擎，不写入数据库、不生成审计记录；切换政策版本或修改规则后可立即复算。</span>
    </div>
  );
}

export function PolicyCenter() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState("");
  const [ruleEditor, setRuleEditor] = useState<RuleEditorState | null>(null);
  const [createState, setCreateState] = useState<CreatePolicyState | null>(null);
  const [simTicketId, setSimTicketId] = useState("");
  const [simFields, setSimFields] = useState("");
  const [simDate, setSimDate] = useState("2026-12-20");
  const [simGrade, setSimGrade] = useState("");
  const [simCityTier, setSimCityTier] = useState("");
  const [simNights, setSimNights] = useState("");
  const [simTotal, setSimTotal] = useState("");
  const [simulation, setSimulation] = useState<PolicyResult | null>(null);

  const policiesQuery = useQuery({queryKey: ["policies"], queryFn: api.policies});
  const documentsQuery = useQuery({queryKey: ["documents"], queryFn: api.documents});
  const policies = useMemo(() => policiesQuery.data || [], [policiesQuery.data]);
  const documents = useMemo(() => documentsQuery.data || [], [documentsQuery.data]);
  const selected = policies.find((item) => item.id === selectedId) || policies[0];

  useEffect(() => {
    if (!policies.length) return;
    if (!selectedId || !policies.some((item) => item.id === selectedId)) {
      const active = policies.find((item) => item.status === "active");
      setSelectedId((active || policies[0]).id);
    }
  }, [policies, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    setSimulation(null);
  }, [selectedId]);

  const refresh = () => {
    queryClient.invalidateQueries({queryKey: ["policies"]});
    queryClient.invalidateQueries({queryKey: ["documents"]});
    queryClient.invalidateQueries({queryKey: ["dashboard"]});
  };

  const showError = (error: unknown) => {
    const friendly = humanizeError(error);
    toast.error(friendly.message, friendly.technicalDetail);
  };

  const ruleMutation = useMutation({
    mutationFn: async (payload: {ruleId?: string; rule: Record<string, unknown>; enabled?: boolean}) => {
      if (!selected) throw new Error("未选择政策");
      if (payload.enabled !== undefined && payload.ruleId) {
        return api.updatePolicyRule(selected.id, payload.ruleId, {enabled: payload.enabled});
      }
      if (payload.ruleId) return api.updatePolicyRule(selected.id, payload.ruleId, payload.rule);
      return api.addPolicyRule(selected.id, payload.rule);
    },
    onSuccess: () => {
      refresh();
      setRuleEditor(null);
      toast.success("规则已保存，试算结果将同步使用最新配置");
    },
    onError: showError
  });

  const deleteRuleMutation = useMutation({
    mutationFn: (rule: PolicyRule) => api.deletePolicyRule(rule.policy_id || selected?.id || "", rule.id),
    onSuccess: () => {
      refresh();
      toast.info("规则已删除");
    },
    onError: showError
  });

  const activateMutation = useMutation({
    mutationFn: (policy: PolicyRecord) => api.activatePolicy(policy.id),
    onSuccess: (policy) => {
      refresh();
      setSelectedId(policy.id);
      toast.success(`已激活 ${policy.name} v${policy.version}`);
    },
    onError: showError
  });

  const archiveMutation = useMutation({
    mutationFn: (policy: PolicyRecord) => api.archivePolicy(policy.id),
    onSuccess: () => {
      refresh();
      toast.info("政策版本已归档");
    },
    onError: showError
  });

  const createMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.createPolicy(payload),
    onSuccess: (policy) => {
      refresh();
      setSelectedId(policy.id);
      setCreateState(null);
      toast.success(`已创建草稿 v${policy.version}，确认规则后请手动激活`);
    },
    onError: showError
  });

  const simulateMutation = useMutation({
    mutationFn: () => {
      if (!selected) throw new Error("请先选择政策版本");
      let fields: unknown;
      try {
        fields = JSON.parse(simFields || "{}");
      } catch {
        throw new Error("票据字段 JSON 格式不正确");
      }
      if (!fields || typeof fields !== "object" || Array.isArray(fields)) {
        throw new Error("票据字段必须是 JSON 对象");
      }
      const context: Record<string, unknown> = {evaluation_date: simDate || undefined};
      if (simGrade.trim()) context.grade = simGrade.trim().toUpperCase();
      if (simCityTier.trim()) context.city_tier = Number(simCityTier);
      if (simNights.trim()) context.nights = Number(simNights);
      if (simTotal.trim()) context.total_reimbursement_amount = Number(simTotal);
      return api.simulatePolicy({policy_id: selected.id, fields, context});
    },
    onSuccess: (result) => {
      setSimulation(result);
      toast.success("试算完成，未写入数据库");
    },
    onError: showError
  });

  const chooseTicket = (ticketId: string) => {
    setSimTicketId(ticketId);
    const ticket = documents.find((item) => item.id === ticketId);
    if (!ticket) {
      setSimFields("");
      return;
    }
    setSimFields(JSON.stringify(ticket.fields, null, 2));
    setSimDate(ticket.evaluation_date || "2026-12-20");
    setSimGrade(ticket.employee_grade || "");
    setSimCityTier(ticket.city_tier == null ? "" : String(ticket.city_tier));
    setSimNights(ticket.nights == null ? "" : String(ticket.nights));
    setSimTotal(ticket.total_reimbursement_amount == null ? "" : String(ticket.total_reimbursement_amount));
    setSimulation(null);
  };

  const openCreate = () => {
    setCreateState({
      name: "",
      version: "1.0.0",
      effective_from: "2026-01-01",
      effective_to: "2027-12-31",
      notes: "",
      rules: []
    });
  };

  const openClone = () => {
    if (!selected) return;
    setCreateState({
      name: selected.name,
      version: bumpVersion(selected.version),
      effective_from: selected.effective_from || "2026-01-01",
      effective_to: selected.effective_to || "2027-12-31",
      notes: `基于 v${selected.version} 复制的新版本草稿`,
      rules: selected.rules.map(({id: _id, policy_id: _policyId, ...rule}) => rule as unknown as Record<string, unknown>)
    });
  };

  const openEditRule = (rule: PolicyRule) => {
    setRuleEditor({
      mode: "edit",
      ruleId: rule.id,
      rule_key: rule.rule_key,
      type: rule.type,
      effect: rule.effect,
      priority: String(rule.priority),
      clause_ref: rule.clause_ref,
      message_template: rule.message_template,
      scopeText: JSON.stringify(rule.scope || {}, null, 2),
      conditionText: JSON.stringify(rule.condition || {}, null, 2),
      enabled: rule.enabled
    });
  };

  const submitRule = () => {
    if (!ruleEditor) return;
    let scope: unknown;
    let condition: unknown;
    try {
      scope = JSON.parse(ruleEditor.scopeText || "{}");
      condition = JSON.parse(ruleEditor.conditionText || "{}");
    } catch {
      toast.error("Scope 或 Condition 不是合法 JSON");
      return;
    }
    const payload = {
      rule_key: ruleEditor.rule_key.trim(),
      type: ruleEditor.type,
      effect: ruleEditor.effect,
      priority: Number(ruleEditor.priority || 0),
      clause_ref: ruleEditor.clause_ref.trim(),
      message_template: ruleEditor.message_template.trim(),
      scope,
      condition,
      enabled: ruleEditor.enabled
    };
    ruleMutation.mutate({ruleId: ruleEditor.mode === "edit" ? ruleEditor.ruleId : undefined, rule: payload});
  };

  const submitCreate = () => {
    if (!createState) return;
    createMutation.mutate({
      name: createState.name.trim(),
      version: createState.version.trim(),
      effective_from: createState.effective_from || null,
      effective_to: createState.effective_to || null,
      notes: createState.notes,
      source_doc: "policy-center",
      rules: createState.rules
    });
  };

  const isArchived = selected?.status === "archived";
  const simulationMatched = simulation?.matched_rules || [];

  return (
    <main className="workspace policy-center">
      <section className="panel policy-hero">
        <div className="section-head">
          <div>
            <p className="eyebrow">Policy-as-Code</p>
            <h1>政策中心</h1>
            <p className="lead">把报销制度变成可版本化、可试算、可审计的规则。生效政策变更会立即作用于新评估，并记录 policy_id、version 与 clause_ref。</p>
          </div>
          <div className="actions">
            <Button variant="secondary" icon={<Plus size={16} />} onClick={openCreate}>新建政策草稿</Button>
          </div>
        </div>
        <SampleField />
      </section>

      {policiesQuery.isLoading ? (
        <section className="panel"><Skeleton rows={8} /></section>
      ) : (
        <div className="policy-layout">
          <aside className="panel policy-sidebar" aria-label="政策版本列表">
            <div className="section-head">
              <h2>政策版本</h2>
              <span className="status">{policies.length}</span>
            </div>
            <div className="policy-list">
              {policies.map((policy) => (
                <button
                  className={`policy-list-item ${selected?.id === policy.id ? "is-selected" : ""}`}
                  key={policy.id}
                  onClick={() => setSelectedId(policy.id)}
                  type="button"
                >
                  <div className="policy-list-top">
                    <strong>{policy.name}</strong>
                    <span className={`policy-status policy-status-${policy.status}`}>{statusLabel(policy.status)}</span>
                  </div>
                  <small>v{policy.version} · {policy.rules.length} 条规则</small>
                  <small>{policy.effective_from || "不限"} → {policy.effective_to || "长期"}</small>
                </button>
              ))}
              {!policies.length && <EmptyState title="暂无政策，请新建草稿" />}
            </div>
          </aside>

          <div className="policy-main">
            {selected ? (
              <>
                <section className="panel policy-detail" aria-label="政策详情与规则">
                  <div className="section-head">
                    <div>
                      <p className="eyebrow">v{selected.version} · {statusLabel(selected.status)}</p>
                      <h2>{selected.name}</h2>
                      <p className="muted policy-meta">
                        生效 {selected.effective_from || "不限"} → {selected.effective_to || "长期"} · 来源 {selected.source_doc || "manual"}
                      </p>
                      {selected.notes && <p className="policy-notes">{selected.notes}</p>}
                    </div>
                    <div className="actions">
                      {selected.status !== "active" && (
                        <Button variant="secondary" icon={<Power size={15} />} loading={activateMutation.isPending} onClick={() => activateMutation.mutate(selected)}>
                          激活此版本
                        </Button>
                      )}
                      {selected.status !== "active" && (
                        <Button variant="ghost" icon={<Archive size={15} />} loading={archiveMutation.isPending} onClick={() => archiveMutation.mutate(selected)}>
                          归档
                        </Button>
                      )}
                      <Button variant="ghost" icon={<Copy size={15} />} onClick={openClone}>复制为新版本</Button>
                    </div>
                  </div>

                  {selected.status === "active" && (
                    <div className="policy-active-banner">
                      <CheckCircle2 size={17} />
                      <span>当前生效版本。规则修改保存后立即参与政策评估与审计留痕。</span>
                    </div>
                  )}

                  <div className="section-head policy-rules-head">
                    <h3>规则库（{selected.rules.length}）</h3>
                    <Button variant="ghost" icon={<Plus size={15} />} disabled={isArchived} onClick={() => setRuleEditor(emptyRule())}>
                      新增规则
                    </Button>
                  </div>

                  <div className="policy-rule-list">
                    {selected.rules.map((rule) => (
                      <article className={`policy-rule-card ${!rule.enabled ? "is-disabled" : ""}`} key={rule.id}>
                        <div className="policy-rule-head">
                          <label className="rule-toggle" title={isArchived ? "已归档政策不可修改" : "启用/停用规则"}>
                            <input
                              type="checkbox"
                              checked={rule.enabled}
                              disabled={isArchived}
                              onChange={(event) => ruleMutation.mutate({ruleId: rule.id, rule: {}, enabled: event.target.checked})}
                            />
                            <span>{rule.enabled ? "已启用" : "已停用"}</span>
                          </label>
                          <div className="policy-rule-title">
                            <strong>{rule.rule_key}</strong>
                            <span className={`pill ${rule.effect === "block" ? "danger" : rule.effect === "warn" ? "warn" : "info"}`}>{effectLabel(rule.effect)}</span>
                            <code>{rule.type}</code>
                          </div>
                          <div className="actions">
                            <span className="pill">优先级 {rule.priority}</span>
                            <button className="btn btn-ghost btn-inline" type="button" disabled={isArchived} onClick={() => openEditRule(rule)}><Pencil size={14} /> 编辑</button>
                            <button className="btn btn-ghost btn-inline" type="button" disabled={isArchived} onClick={() => {
                              if (window.confirm(`确认删除规则 ${rule.rule_key}？`)) deleteRuleMutation.mutate(rule);
                            }}><Trash2 size={14} /> 删除</button>
                          </div>
                        </div>
                        <p className="policy-clause">{rule.clause_ref}</p>
                        <p className="policy-message">{rule.message_template}</p>
                        <div className="policy-rule-json">
                          <span><b>scope</b> {JSON.stringify(rule.scope)}</span>
                          <span><b>condition</b> {JSON.stringify(rule.condition)}</span>
                        </div>
                      </article>
                    ))}
                    {!selected.rules.length && <EmptyState title="暂无规则，点击「新增规则」开始配置" />}
                  </div>
                </section>

                <section className="panel policy-simulator" aria-label="政策试算">
                  <div className="section-head">
                    <div>
                      <p className="eyebrow">Dry Run</p>
                      <h2>政策试算</h2>
                      <p className="muted">选择一张历史票据或直接编辑字段，查看所选政策版本命中哪些规则与条款。</p>
                    </div>
                    <Button variant="secondary" icon={<FlaskConical size={16} />} loading={simulateMutation.isPending} disabled={!simFields.trim()} onClick={() => simulateMutation.mutate()}>
                      开始试算
                    </Button>
                  </div>
                  <div className="sim-grid">
                    <div className="sim-form">
                      <label className="field field-full">
                        <span>选择票据</span>
                        <GlassSelect
                          ariaLabel="选择票据"
                          value={simTicketId}
                          onChange={chooseTicket}
                          options={[
                            {value: "", label: "不选择，手动填写字段"},
                            ...documents.map((doc: DocumentRecord) => ({
                              value: doc.id,
                              label: `${doc.filename} · ${doc.fields.seller_name || "待识别"} · ${doc.fields.total_amount ?? "—"}`
                            }))
                          ]}
                        />
                      </label>
                      <label className="field field-full">
                        <span>票据字段 JSON（可修改金额/日期/抬头后复算）</span>
                        <textarea rows={11} value={simFields} onChange={(event) => setSimFields(event.target.value)} placeholder='{"document_type":"发票","seller_name":"...","total_amount":2388,...}' />
                      </label>
                      <div className="sim-context-grid">
                        <label className="field"><span>评估日期</span><input value={simDate} onChange={(event) => setSimDate(event.target.value)} placeholder="YYYY-MM-DD" /></label>
                        <label className="field"><span>职级 grade</span><input value={simGrade} onChange={(event) => setSimGrade(event.target.value)} placeholder="P5 / P6 / P7" /></label>
                        <label className="field"><span>城市等级 city_tier</span><input value={simCityTier} onChange={(event) => setSimCityTier(event.target.value)} placeholder="1 / 2" /></label>
                        <label className="field"><span>住宿晚数 nights</span><input value={simNights} onChange={(event) => setSimNights(event.target.value)} placeholder="默认 1" /></label>
                        <label className="field field-full"><span>本次报销总额（可选）</span><input value={simTotal} onChange={(event) => setSimTotal(event.target.value)} placeholder="用于 5000 元总额审批规则" /></label>
                      </div>
                    </div>
                    <div className="sim-result" aria-live="polite">
                      {simulation ? (
                        <>
                          <div className="sim-result-head">
                            <div>
                              <small>试算结果 · {simulation.policy_name || selected.name} v{simulation.policy_version || selected.version}</small>
                              <h3>命中 {simulationMatched.length} 条规则</h3>
                            </div>
                            <StatusBadge value={simulation.status || "unchecked"} />
                          </div>
                          <div className="sim-metrics">
                            <span className="pill">风险分 {simulation.risk_score ?? simulation.risk_result?.risk_score ?? 0}/100</span>
                            <span className="pill">拦截 {simulation.blockers?.length || 0}</span>
                            <span className="pill">提醒 {simulation.warnings?.length || 0}</span>
                            {simulation.requires_approval && <span className="pill warn">需专项审批</span>}
                          </div>
                          {simulationMatched.length ? (
                            <div className="sim-rule-list">
                              {simulationMatched.map((rule) => (
                                <article className={`sim-rule sim-rule-${rule.effect}`} key={`${rule.rule_id}-${rule.rule_key}`}>
                                  <div className="sim-rule-head">
                                    <strong>{rule.rule_key}</strong>
                                    <span className={`pill ${rule.effect === "block" ? "danger" : rule.effect === "warn" ? "warn" : "info"}`}>{effectLabel(rule.effect)}</span>
                                    <small>优先级 {rule.priority}</small>
                                  </div>
                                  <p>{rule.detail}</p>
                                  <blockquote>{rule.clause_ref}</blockquote>
                                </article>
                              ))}
                            </div>
                          ) : (
                            <div className="risk-pass-line"><CheckCircle2 size={16} /> 未命中任何规则，试算通过。</div>
                          )}
                          {(simulation.blockers?.length || 0) > 0 && (
                            <div className="sim-message-block">
                              <h4>拦截项</h4>
                              {simulation.blockers?.map((item) => <p className="sim-block" key={item}>{item}</p>)}
                            </div>
                          )}
                          {(simulation.warnings?.length || 0) > 0 && (
                            <div className="sim-message-block">
                              <h4>提醒项</h4>
                              {simulation.warnings?.map((item) => <p className="sim-warn" key={item}>{item}</p>)}
                            </div>
                          )}
                        </>
                      ) : (
                        <div className="sim-placeholder">
                          <FlaskConical size={28} />
                          <strong>等待试算</strong>
                          <p className="muted">选择票据后点击「开始试算」。这里会返回命中规则、effect、detail 与条款 clause_ref。</p>
                        </div>
                      )}
                    </div>
                  </div>
                </section>
              </>
            ) : (
              <section className="panel"><EmptyState title="请选择政策版本" /></section>
            )}
          </div>
        </div>
      )}

      <PolicyDraftPanel />
      <PolicyReplayPanel policies={policies} />

      {ruleEditor && (
        <div className="dialog-backdrop" role="presentation">
          <section className="dialog policy-dialog" role="dialog" aria-modal="true" aria-label="编辑规则">
            <div className="section-head">
              <div>
                <p className="eyebrow">{ruleEditor.mode === "create" ? "New Rule" : "Edit Rule"}</p>
                <h2>{ruleEditor.mode === "create" ? "新增规则" : "编辑规则"}</h2>
              </div>
              <button className="btn btn-ghost btn-inline" type="button" aria-label="关闭规则编辑" onClick={() => setRuleEditor(null)}><X size={16} /></button>
            </div>
            <div className="policy-form-grid">
              <label className="field"><span>rule_key</span><input value={ruleEditor.rule_key} onChange={(event) => setRuleEditor({...ruleEditor, rule_key: event.target.value})} placeholder="meal_threshold" /></label>
              <label className="field"><span>规则类型 type</span>
                <GlassSelect
                  ariaLabel="规则类型 type"
                  value={ruleEditor.type}
                  onChange={(value) => setRuleEditor({...ruleEditor, type: value})}
                  options={RULE_TYPES.map(([value, label]) => ({value, label}))}
                />
              </label>
              <label className="field"><span>效果 effect</span>
                <GlassSelect
                  ariaLabel="效果 effect"
                  value={ruleEditor.effect}
                  onChange={(value) => setRuleEditor({...ruleEditor, effect: value})}
                  options={EFFECTS.map(([value, label]) => ({value, label}))}
                />
              </label>
              <label className="field"><span>优先级 priority（越大越先）</span><input value={ruleEditor.priority} onChange={(event) => setRuleEditor({...ruleEditor, priority: event.target.value})} /></label>
              <label className="field field-full"><span>条款引用 clause_ref</span><input value={ruleEditor.clause_ref} onChange={(event) => setRuleEditor({...ruleEditor, clause_ref: event.target.value})} placeholder="第 5.3 条 ..." /></label>
              <label className="field field-full"><span>文案模板 message_template</span><input value={ruleEditor.message_template} onChange={(event) => setRuleEditor({...ruleEditor, message_template: event.target.value})} placeholder="例如：{category} 类金额超过建议阈值 {threshold:.2f} 元" /></label>
              <label className="field field-full"><span>作用域 scope（JSON）</span><textarea rows={4} value={ruleEditor.scopeText} onChange={(event) => setRuleEditor({...ruleEditor, scopeText: event.target.value})} /></label>
              <label className="field field-full"><span>条件 condition（JSON）</span><textarea rows={4} value={ruleEditor.conditionText} onChange={(event) => setRuleEditor({...ruleEditor, conditionText: event.target.value})} /></label>
              <label className="rule-toggle field-full"><input type="checkbox" checked={ruleEditor.enabled} onChange={(event) => setRuleEditor({...ruleEditor, enabled: event.target.checked})} /><span>保存后立即启用</span></label>
            </div>
            <div className="dialog-actions">
              <Button variant="ghost" onClick={() => setRuleEditor(null)}>取消</Button>
              <Button variant="primary" icon={<Save size={15} />} loading={ruleMutation.isPending} onClick={submitRule}>保存规则</Button>
            </div>
          </section>
        </div>
      )}

      {createState && (
        <div className="dialog-backdrop" role="presentation">
          <section className="dialog policy-dialog" role="dialog" aria-modal="true" aria-label="新建政策草稿">
            <div className="section-head">
              <div>
                <p className="eyebrow">Draft Version</p>
                <h2>新建政策草稿</h2>
              </div>
              <button className="btn btn-ghost btn-inline" type="button" aria-label="关闭新建政策" onClick={() => setCreateState(null)}><X size={16} /></button>
            </div>
            <p className="muted">新版本始终以草稿创建，不会自动激活；确认规则后请点击「激活此版本」。</p>
            <div className="policy-form-grid">
              <label className="field field-full"><span>政策名称</span><input value={createState.name} onChange={(event) => setCreateState({...createState, name: event.target.value})} /></label>
              <label className="field"><span>版本号 version</span><input value={createState.version} onChange={(event) => setCreateState({...createState, version: event.target.value})} /></label>
              <label className="field"><span>生效日期</span><input value={createState.effective_from} onChange={(event) => setCreateState({...createState, effective_from: event.target.value})} /></label>
              <label className="field"><span>失效日期</span><input value={createState.effective_to} onChange={(event) => setCreateState({...createState, effective_to: event.target.value})} /></label>
              <label className="field field-full"><span>备注</span><textarea rows={3} value={createState.notes} onChange={(event) => setCreateState({...createState, notes: event.target.value})} /></label>
            </div>
            <p className="muted">将复制 {createState.rules.length} 条规则。</p>
            <div className="dialog-actions">
              <Button variant="ghost" onClick={() => setCreateState(null)}>取消</Button>
              <Button variant="primary" icon={<Plus size={15} />} loading={createMutation.isPending} disabled={!createState.name.trim() || !createState.version.trim()} onClick={submitCreate}>创建草稿</Button>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
