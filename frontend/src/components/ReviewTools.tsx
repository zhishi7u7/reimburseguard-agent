import {useEffect, useMemo, useState} from "react";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {BadgeCheck, ClipboardList, FileSearch, MessageSquarePlus, ScanSearch, ShieldAlert, UserCheck} from "lucide-react";
import {api} from "../lib/apiClient";
import {getActor, subscribeActor} from "../lib/actor";
import {humanizeError} from "../lib/humanizeError";
import type {DocumentRecord} from "../types";
import {Button} from "./Button";
import {GlassSelect} from "./GlassSelect";
import {useToast} from "./ToastProvider";

const FIELD_OPTIONS: Array<[string, string]> = [
  ["total_amount", "总金额"],
  ["subtotal_amount", "金额"],
  ["tax_amount", "税额"],
  ["seller_name", "销售方/商户"],
  ["buyer_name", "购买方"],
  ["buyer_tax_id", "购买方税号"],
  ["invoice_number", "发票号码"],
  ["invoice_code", "发票代码"],
  ["issue_date", "开票日期"],
  ["line_items", "明细项目"],
  ["category", "消费类别"]
];

export function FieldTracePanel({document}: {document: DocumentRecord}) {
  const [field, setField] = useState("total_amount");
  useEffect(() => {
    const handler = (event: Event) => {
      const next = String((event as CustomEvent<string>).detail || "");
      if (FIELD_OPTIONS.some(([key]) => key === next)) setField(next);
    };
    window.addEventListener("rg-trace-field", handler);
    return () => window.removeEventListener("rg-trace-field", handler);
  }, []);
  const traceQuery = useQuery({
    queryKey: ["trace", document.id, field],
    queryFn: () => (typeof api.traceField === "function" ? api.traceField(document.id, field) : Promise.resolve(null)),
    enabled: !!document.id && !!field
  });
  const trace = traceQuery.data;
  const parts = useMemo(() => {
    if (!trace?.found || trace.start < 0) return null;
    const base = trace.snippet_start ?? 0;
    const localStart = Math.max(0, trace.start - base);
    const localEnd = Math.max(localStart, trace.end - base);
    return {
      before: trace.snippet.slice(0, localStart),
      match: trace.snippet.slice(localStart, localEnd),
      after: trace.snippet.slice(localEnd)
    };
  }, [trace]);
  return (
    <section className="panel field-trace-panel" aria-label="原件字段溯源">
      <div className="section-head">
        <div>
          <p className="eyebrow">Source Trace</p>
          <h2><ScanSearch size={18} /> 原件片段溯源</h2>
          <p className="muted">选择字段或点击风险 evidence 中的字段，在 OCR 原文中高亮定位来源。</p>
        </div>
        <label className="field trace-select">
          <span>定位字段</span>
          <GlassSelect
            ariaLabel="选择溯源字段"
            value={field}
            onChange={setField}
            options={FIELD_OPTIONS.map(([value, label]) => ({value, label: `${label} · ${value}`}))}
          />
        </label>
      </div>
      {traceQuery.isLoading ? (
        <p className="muted">正在检索 OCR 原文…</p>
      ) : trace ? (
        <div className={`trace-result ${trace.found ? "is-found" : "is-missing"}`}>
          <div className="trace-meta">
            <span className={`pill ${trace.found ? "ok" : "warn"}`}>{trace.found ? "已定位" : "未定位"}</span>
            <strong>{trace.label}</strong>
            <span>当前值：{String(trace.value ?? "—")}</span>
            <small>{trace.message}</small>
          </div>
          <pre className="trace-snippet">
            {parts ? (
              <>
                {parts.before}
                <mark>{parts.match}</mark>
                {parts.after}
              </>
            ) : trace.snippet || "（OCR 原文为空）"}
          </pre>
        </div>
      ) : (
        <p className="muted">暂无溯源结果</p>
      )}
    </section>
  );
}

export function InvoiceVerifyPanel({document}: {document: DocumentRecord}) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const verification = document.verification;
  const mutation = useMutation({
    mutationFn: () => api.verifyInvoice(document.id, "mock"),
    onSuccess: (result) => {
      queryClient.invalidateQueries({queryKey: ["document", document.id]});
      queryClient.invalidateQueries({queryKey: ["audit", document.id]});
      queryClient.invalidateQueries({queryKey: ["dashboard"]});
      queryClient.invalidateQueries({queryKey: ["notifications"]});
      toast[result.verification.valid ? "success" : "error"](result.verification.message || "发票查验完成");
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });
  return (
    <section className="panel invoice-verify-panel" aria-label="发票查验">
      <div className="section-head">
        <div>
          <p className="eyebrow">Invoice Verification</p>
          <h2><BadgeCheck size={18} /> 发票查验</h2>
          <p className="muted">当前默认使用本地 mock 查验器；可切换外部 HTTP 查验，查验失败会阻断自动提交并写入审计。</p>
        </div>
        <Button variant="secondary" icon={<BadgeCheck size={15} />} loading={mutation.isPending} onClick={() => mutation.mutate()}>
          {verification ? "重新查验" : "执行发票查验"}
        </Button>
      </div>
      {verification && verification.status ? (
        <div className={`verification-box ${verification.valid ? "is-valid" : "is-invalid"}`}>
          <span className={`pill ${verification.valid ? "ok" : "danger"}`}>{verification.valid ? "查验通过" : "查验未通过"}</span>
          <strong>{verification.message}</strong>
          <small>状态 {verification.status} · 渠道 {verification.provider} · 查验时间 {verification.checked_at}</small>
        </div>
      ) : (
        <p className="muted">尚未查验。点击「执行发票查验」将调用查验器并重新运行风控与政策校验。</p>
      )}
    </section>
  );
}

function actionLabel(action: string) {
  return {
    claim: "认领",
    assign: "指派",
    comment: "补充意见",
    request_info: "要求补件",
    resolve: "复核通过",
    reject: "退回/放弃",
    approve_exception: "例外通过"
  }[action] || action;
}

export function ReviewWorkflowCard({document, onChanged}: {document: DocumentRecord; onChanged: () => void}) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [actor, setLocalActor] = useState(getActor());
  const [templateId, setTemplateId] = useState("");
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState(document.assigned_to || "");
  const [appealReason, setAppealReason] = useState("");
  const [resolution, setResolution] = useState("");
  const [appealTarget, setAppealTarget] = useState("");
  useEffect(() => subscribeActor(setLocalActor), []);
  const templatesQuery = useQuery({
    queryKey: ["review-templates"],
    queryFn: () => (typeof api.reviewTemplates === "function" ? api.reviewTemplates() : Promise.resolve([]))
  });
  const actionsQuery = useQuery({
    queryKey: ["review-actions", document.id],
    queryFn: () => (typeof api.reviewActions === "function" ? api.reviewActions(document.id) : Promise.resolve([]))
  });
  const appealsQuery = useQuery({
    queryKey: ["appeals", document.id],
    queryFn: () => (typeof api.appeals === "function" ? api.appeals(document.id) : Promise.resolve([]))
  });
  const templates = templatesQuery.data || [];
  const appeals = appealsQuery.data || [];
  const pendingAppeals = appeals.filter((item) => item.status === "pending");
  const canReview = actor.role === "reviewer" || actor.role === "admin";

  const showError = (error: unknown) => {
    const friendly = humanizeError(error);
    toast.error(friendly.message, friendly.technicalDetail);
  };
  const refresh = () => {
    queryClient.invalidateQueries({queryKey: ["document", document.id]});
    queryClient.invalidateQueries({queryKey: ["audit", document.id]});
    queryClient.invalidateQueries({queryKey: ["review-actions", document.id]});
    queryClient.invalidateQueries({queryKey: ["appeals", document.id]});
    queryClient.invalidateQueries({queryKey: ["notifications"]});
    queryClient.invalidateQueries({queryKey: ["dashboard"]});
    onChanged();
  };
  const actionMutation = useMutation({
    mutationFn: (payload: Record<string, string>) => api.createReviewAction(document.id, payload),
    onSuccess: (data) => {
      refresh();
      toast.success(`复核动作已记录：${actionLabel(data.review_action.action)}`);
      if (data.review_action.action !== "assign") setNote("");
    },
    onError: showError
  });
  const appealMutation = useMutation({
    mutationFn: () => api.createAppeal(document.id, appealReason),
    onSuccess: () => {
      setAppealReason("");
      refresh();
      toast.success("申诉已提交，等待财务复核");
    },
    onError: showError
  });
  const resolveMutation = useMutation({
    mutationFn: ({id, status}: {id: string; status: "approved" | "rejected"}) =>
      api.resolveAppeal(id, {status, resolution}),
    onSuccess: (appeal) => {
      setResolution("");
      setAppealTarget("");
      refresh();
      toast.success(`申诉已${appeal.status === "approved" ? "通过" : "驳回"}`);
    },
    onError: showError
  });

  const pickTemplate = (id: string) => {
    setTemplateId(id);
    const found = templates.find((item) => item.id === id);
    if (found) setNote(found.note);
  };
  const runAction = (action: string) => {
    actionMutation.mutate({action, note: note.trim(), assignee: assignee.trim()});
  };

  return (
    <section className="panel review-workflow-card" aria-label="复核协同与申诉">
      <div className="section-head">
        <div>
          <p className="eyebrow">Review Workflow</p>
          <h2><ClipboardList size={18} /> 复核协同与员工申诉</h2>
          <p className="muted">
            当前身份：<b>{actor.name}</b>（{actor.role}）· 处理人 {document.assigned_to || "未认领"} · 复核状态 {document.review_status || "open"}
          </p>
        </div>
        <span className="pill">{document.review_status || "open"}</span>
      </div>

      {canReview ? (
        <div className="workflow-action-area">
          <div className="workflow-top-row">
            <label className="field">
              <span>快捷意见模板</span>
              <GlassSelect
                ariaLabel="快捷意见模板"
                value={templateId}
                onChange={pickTemplate}
                options={[
                  {value: "", label: "选择模板自动填充"},
                  ...templates.map((item) => ({value: item.id, label: item.title}))
                ]}
              />
            </label>
            <label className="field">
              <span>指派给（财务同事）</span>
              <input value={assignee} onChange={(event) => setAssignee(event.target.value)} placeholder="例如：王审核" />
            </label>
            <Button variant="ghost" icon={<UserCheck size={15} />} disabled={!assignee.trim()} loading={actionMutation.isPending} onClick={() => runAction("assign")}>
              指派
            </Button>
          </div>
          <label className="field field-full">
            <span>复核意见 / 补件说明</span>
            <textarea rows={3} value={note} onChange={(event) => setNote(event.target.value)} placeholder="填写复核意见，或从快捷模板选择后修改" />
          </label>
          <div className="workflow-buttons">
            <Button variant="secondary" icon={<UserCheck size={15} />} loading={actionMutation.isPending} onClick={() => runAction("claim")}>认领</Button>
            <Button variant="ghost" icon={<MessageSquarePlus size={15} />} loading={actionMutation.isPending} onClick={() => runAction("comment")}>补充意见</Button>
            <Button variant="ghost" icon={<ShieldAlert size={15} />} loading={actionMutation.isPending} onClick={() => runAction("request_info")}>要求补件</Button>
            <Button variant="secondary" loading={actionMutation.isPending} onClick={() => runAction("resolve")}>复核通过</Button>
            <Button variant="secondary" loading={actionMutation.isPending} onClick={() => runAction("approve_exception")}>例外通过</Button>
            <Button variant="danger" loading={actionMutation.isPending} onClick={() => { if (window.confirm("确认退回/放弃本张票据？")) runAction("reject"); }}>退回/放弃</Button>
          </div>
        </div>
      ) : (
        <p className="policy-hint"><ShieldAlert size={16} /> 当前为员工身份：可对结论提交申诉；认领、指派、补件与复核通过需切换为财务复核或管理员。</p>
      )}

      <div className="workflow-two-col">
        <div>
          <h3><FileSearch size={16} /> 协同记录</h3>
          <div className="workflow-timeline">
            {(actionsQuery.data || []).length === 0 && <p className="muted">暂无复核协同记录。</p>}
            {(actionsQuery.data || []).map((action) => (
              <article className="workflow-entry" key={action.id}>
                <div><strong>{actionLabel(action.action)}</strong><small>{action.actor} · {action.role} · {action.created_at.slice(0, 19).replace("T", " ")}</small></div>
                {action.assignee && <span className="pill">指派 {action.assignee}</span>}
                {action.note && <p>{action.note}</p>}
              </article>
            ))}
          </div>
        </div>
        <div>
          <h3><MessageSquarePlus size={16} /> 员工申诉与处理</h3>
          <div className="appeal-form">
            <textarea rows={2} value={appealReason} onChange={(event) => setAppealReason(event.target.value)} placeholder="员工：说明异议理由或补充业务背景" />
            <Button variant="secondary" disabled={!appealReason.trim()} loading={appealMutation.isPending} onClick={() => appealMutation.mutate()}>提交申诉</Button>
          </div>
          <div className="appeal-list">
            {appeals.length === 0 && <p className="muted">暂无申诉记录。</p>}
            {appeals.map((appeal) => (
              <article className="appeal-item" key={appeal.id}>
                <div>
                  <span className={`pill ${appeal.status === "pending" ? "warn" : appeal.status === "approved" ? "ok" : "danger"}`}>{appeal.status}</span>
                  <strong> {appeal.requested_by || "员工"}</strong>
                  <small> · {appeal.created_at.slice(0, 19).replace("T", " ")}</small>
                </div>
                <p>{appeal.reason}</p>
                {appeal.status === "pending" && canReview ? (
                  <>
                    {appealTarget === appeal.id ? (
                      <div className="appeal-resolve-box">
                        <textarea rows={2} value={resolution} onChange={(event) => setResolution(event.target.value)} placeholder="填写申诉处理意见" />
                        <div className="actions">
                          <Button variant="secondary" loading={resolveMutation.isPending} onClick={() => resolveMutation.mutate({id: appeal.id, status: "approved"})}>同意申诉</Button>
                          <Button variant="danger" loading={resolveMutation.isPending} onClick={() => resolveMutation.mutate({id: appeal.id, status: "rejected"})}>驳回申诉</Button>
                        </div>
                      </div>
                    ) : (
                      <Button variant="ghost" onClick={() => setAppealTarget(appeal.id)}>处理申诉</Button>
                    )}
                  </>
                ) : appeal.status !== "pending" ? (
                  <p className="muted">处理结果：{appeal.resolution} · {appeal.resolved_by} · {appeal.resolved_at.slice(0, 19).replace("T", " ")}</p>
                ) : null}
              </article>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
