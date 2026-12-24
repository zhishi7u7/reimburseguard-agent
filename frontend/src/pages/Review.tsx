import {useEffect, useRef, useState} from "react";
import {Link, useParams} from "react-router-dom";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {api} from "../lib/apiClient";
import {agentStatusFromEvent, currentRoundEvents} from "../lib/agentNarration";
import {humanizeError} from "../lib/humanizeError";
import type {AgentRun, AutomationRun, ReimbursementInfo, SseEvent} from "../types";
import {AgentAvatar} from "../components/AgentAvatar";
import {ApprovalCard} from "../components/ApprovalCard";
import {ArtifactPanel, type FieldForm} from "../components/ArtifactPanel";
import {CommandBar} from "../components/CommandBar";
import {ConfirmDialog} from "../components/ConfirmDialog";
import {EmptyState} from "../components/EmptyState";
import {HumanReviewCard} from "../components/HumanReviewCard";
import {Lightbox} from "../components/Lightbox";
import {RunTranscript} from "../components/RunTranscript";
import {FieldTracePanel, InvoiceVerifyPanel, ReviewWorkflowCard} from "../components/ReviewTools";
import {Skeleton} from "../components/Skeleton";
import {StatusBadge} from "../components/StatusBadge";
import {DetailDisclosure} from "../components/DetailDisclosure";
import {useToast} from "../components/ToastProvider";
import {useSseStream} from "../hooks/useSseStream";

type FlashTarget = "snapshot" | "fields" | "match" | "policy";

function screenshotUrl(run: AutomationRun) {
  const name = run.screenshot_path?.split(/[\\/]/).filter(Boolean).pop();
  return name ? `/screenshots/${name}` : "";
}

function toolToFlash(tool: string): FlashTarget | null {
  if (tool === "match_transaction") return "match";
  if (tool === "policy_check") return "policy";
  if (tool === "extract_fields") return "fields";
  return null;
}

export function Review() {
  const {documentId = ""} = useParams();
  const toast = useToast();
  const queryClient = useQueryClient();
  const stream = useSseStream();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmRunId, setConfirmRunId] = useState("");
  const [awaitingConfirm, setAwaitingConfirm] = useState(false);
  const [localAgentEvents, setLocalAgentEvents] = useState<SseEvent[]>([]);
  const [flash, setFlash] = useState<{target: FlashTarget; nonce: number} | undefined>();
  const [activeTarget, setActiveTarget] = useState<FlashTarget | undefined>();
  const [focusField, setFocusField] = useState("");
  const [evidencePreview, setEvidencePreview] = useState<{src: string; title: string} | null>(null);
  const roundRef = useRef(0);
  const evidenceRef = useRef<HTMLElement | null>(null);

  const documentQuery = useQuery({queryKey: ["document", documentId], queryFn: () => api.document(documentId), enabled: !!documentId});
  const auditQuery = useQuery({queryKey: ["audit", documentId], queryFn: () => api.audit(documentId), enabled: !!documentId});
  const automationQuery = useQuery({queryKey: ["automation", documentId], queryFn: () => api.automationRuns(documentId), enabled: !!documentId});
  const actionPlanQuery = useQuery({queryKey: ["action-plan", documentId], queryFn: () => api.actionPlan(documentId), enabled: !!documentId});
  const agentRunsQuery = useQuery({queryKey: ["agent-runs", documentId], queryFn: () => api.agentRuns(documentId), enabled: !!documentId});
  const agentConfigQuery = useQuery({queryKey: ["agent-config"], queryFn: api.agentConfig});

  const document = documentQuery.data;
  const latestRun = agentRunsQuery.data?.[0];
  const config = agentConfigQuery.data;

  const invalidate = () => {
    queryClient.invalidateQueries({queryKey: ["document", documentId]});
    queryClient.invalidateQueries({queryKey: ["audit", documentId]});
    queryClient.invalidateQueries({queryKey: ["automation", documentId]});
    queryClient.invalidateQueries({queryKey: ["action-plan", documentId]});
    queryClient.invalidateQueries({queryKey: ["agent-runs", documentId]});
    queryClient.invalidateQueries({queryKey: ["dashboard"]});
  };

  const showError = (error: unknown) => {
    const friendly = humanizeError(error);
    toast.error(friendly.message, friendly.technicalDetail);
  };

  const combinedAgentEvents = [...localAgentEvents, ...stream.events];
  const currentAgentEvents = currentRoundEvents(combinedAgentEvents);
  const latestAgentEvent = currentAgentEvents[currentAgentEvents.length - 1] || combinedAgentEvents[combinedAgentEvents.length - 1];
  const agentStatus = agentStatusFromEvent(latestAgentEvent, stream.running);
  const runForConfirm: AgentRun | undefined = latestRun?.status === "waiting_confirmation" ? latestRun : undefined;
  const runIdForConfirm = confirmRunId || runForConfirm?.id || "";
  const latestCurrentDone = [...currentAgentEvents].reverse().find((event) => event.type === "done");
  const currentDocumentBlocksApproval = Boolean(
    document?.processing_stage === "needs_human_review"
      && (
        (document.low_confidence_fields || []).length > 0
        || (document.validation.errors || []).length > 0
        || document.policy_status === "blocked"
      )
  );
  const showQueriedApproval = !!runForConfirm && !currentDocumentBlocksApproval && (!currentAgentEvents.length || latestCurrentDone?.status === "waiting_confirmation");
  const showApproval = !stream.running && !currentDocumentBlocksApproval && (awaitingConfirm || showQueriedApproval);
  const showHumanReview = !showApproval && document?.processing_stage === "needs_human_review";
  const hasStarted = combinedAgentEvents.length > 0 || !!latestRun;

  const handleStreamEvent = (event: SseEvent) => {
    if (event.type === "thinking_done") {
      queryClient.invalidateQueries({queryKey: ["document", documentId]});
      setFlash({target: "snapshot", nonce: Date.now()});
      setActiveTarget("fields");
      window.setTimeout(() => setActiveTarget(undefined), 800);
    }
    if (event.type === "tool_call_started") {
      const target = toolToFlash(String(event.tool_name || ""));
      setActiveTarget(target || undefined);
    }
    if (event.type === "tool_call_finished") {
      queryClient.invalidateQueries({queryKey: ["document", documentId]});
      const target = toolToFlash(String(event.tool_name || ""));
      if (target) setFlash({target, nonce: Date.now()});
      setActiveTarget(undefined);
    }
    if (event.type === "done" || event.type === "error") {
      setActiveTarget(undefined);
    }
  };

  const startAgent = async (message?: string) => {
    const userMessage = message?.trim() || "";
    const round = roundRef.current + 1;
    roundRef.current = round;
    setAwaitingConfirm(false);
    setConfirmOpen(false);
    setLocalAgentEvents((items) => [
      ...items,
      ...stream.events,
      {type: "round_divider", round},
      ...(userMessage ? [{type: "user_message", message: userMessage}] : [])
    ]);
    await stream.start(`/api/documents/${documentId}/agent-run-stream`, {
      onEvent: handleStreamEvent,
      body: userMessage ? {message: userMessage} : undefined
    });
    invalidate();
  };

  const restartConversation = () => {
    stream.reset();
    setLocalAgentEvents([]);
    roundRef.current = 0;
    setAwaitingConfirm(false);
    setConfirmRunId("");
    setConfirmOpen(false);
  };

  useEffect(() => {
    const done = [...stream.events].reverse().find((event: SseEvent) => event.type === "done");
    if (done?.status === "waiting_confirmation") {
      setConfirmRunId(String(done.run_id || ""));
      setAwaitingConfirm(true);
      setConfirmOpen(true);
    }
    if (done?.status && done.status !== "waiting_confirmation") {
      setAwaitingConfirm(false);
    }
  }, [stream.events]);

  const saveMutation = useMutation({
    mutationFn: (values: FieldForm) => api.updateDocument(documentId, values),
    onError: showError
  });

  const matchMutation = useMutation({
    mutationFn: () => api.match(documentId),
    onSuccess: () => {
      invalidate();
      setFlash({target: "match", nonce: Date.now()});
      toast.success("交易匹配已更新");
    },
    onError: showError
  });

  const policyMutation = useMutation({
    mutationFn: () => api.policyCheck(documentId),
    onSuccess: () => {
      invalidate();
      setFlash({target: "policy", nonce: Date.now()});
      toast.success("政策校验已更新");
    },
    onError: showError
  });

  const reimbursementMutation = useMutation({
    mutationFn: (payload: unknown) => api.setReimbursement(documentId, payload),
    onSuccess: () => {
      invalidate();
      setFlash({target: "policy", nonce: Date.now()});
      toast.success("报销模式已更新，政策校验已同步刷新");
    },
    onError: showError
  });

  const confirmNotDuplicateMutation = useMutation({
    mutationFn: () => api.confirmNotDuplicate(documentId),
    onSuccess: () => {
      invalidate();
      setFlash({target: "policy", nonce: Date.now()});
      toast.success("已确认非重复，Agent 可以继续评估");
    },
    onError: showError
  });

  const escalatePolicyMutation = useMutation({
    mutationFn: () => api.escalatePolicy(documentId),
    onSuccess: () => {
      invalidate();
      setFlash({target: "policy", nonce: Date.now()});
      toast.info("已转交审批，并写入审计时间线");
    },
    onError: showError
  });

  const policyExceptionMutation = useMutation({
    mutationFn: (reason: string) => api.policyException(documentId, reason),
    onSuccess: () => {
      invalidate();
      setFlash({target: "policy", nonce: Date.now()});
      toast.success("例外说明已记录，Agent 将继续评估提交流程");
      void startAgent("已补充政策例外说明，请继续完成提交流程");
    },
    onError: showError
  });

  const abandonReviewMutation = useMutation({
    mutationFn: () => api.abandonReview(documentId),
    onSuccess: () => {
      invalidate();
      toast.info("已放弃本张票据，并保留审计记录");
    },
    onError: showError
  });

  const confirmMutation = useMutation({
    mutationFn: (runId: string) => api.agentConfirm(documentId, runId),
    onSuccess: () => {
      setConfirmOpen(false);
      setConfirmRunId("");
      setAwaitingConfirm(false);
      invalidate();
      window.setTimeout(() => evidenceRef.current?.scrollIntoView?.({block: "start", behavior: "smooth"}), 100);
      toast.success("已批准，执行留痕已更新");
    },
    onError: showError
  });

  const rejectMutation = useMutation({
    mutationFn: (payload: {runId: string; reason: string}) => api.agentReject(documentId, payload.runId, payload.reason),
    onSuccess: () => {
      setConfirmOpen(false);
      setConfirmRunId("");
      setAwaitingConfirm(false);
      invalidate();
      toast.info("已驳回提交，你可以修正字段后让 Agent 重新评估");
    },
    onError: showError
  });

  const onSave = (values: FieldForm, rerun: boolean) => {
    saveMutation.mutate(values, {
      onSuccess: () => {
        invalidate();
        setFlash({target: "fields", nonce: Date.now()});
        if (rerun) {
          toast.info("字段已保存，Agent 重新评估中…");
          void startAgent();
        } else {
          toast.success("字段已保存并重新校验");
        }
      }
    });
  };

  const continueReimbursement = async (info: ReimbursementInfo) => {
    try {
      await reimbursementMutation.mutateAsync({mode: "personal", info});
    } catch (error) {
      return;
    }
    toast.info("收款信息已保存，Agent 继续评估中…");
    try {
      await startAgent("个人垫付收款信息已补齐，请继续完成提交流程");
    } catch (error) {
      showError(error);
    }
  };

  if (documentQuery.isLoading) {
    return <main className="workspace"><Skeleton rows={8} /></main>;
  }
  if (!document) {
    return <main className="workspace"><EmptyState title="未找到票据" action={<Link to="/">返回处理台</Link>} /></main>;
  }

  const snapshot: Array<[string, string]> = [
    ["商户", document.fields.seller_name || "—"],
    ["总金额", document.fields.total_amount != null ? String(document.fields.total_amount) : "—"],
    ["消费类别", document.fields.category || "—"],
    ["发票号码", document.fields.invoice_number || "—"]
  ];
  const agentExplainedMessages = [
    latestRun?.public_rationale,
    ...(latestRun?.observations || [])
  ].filter((item): item is string => Boolean(item));

  return (
    <main className="workspace">
      <section className="panel review-head">
        <div>
          <p className="eyebrow">{document.filename}</p>
          <h1>{document.fields.seller_name || (document.processing_stage === "uploaded" ? "待理解字段票据" : "待审核票据")}</h1>
          <small>{document.created_at} · {document.source_channel}</small>
        </div>
        <div className="actions">
          <Link className="btn btn-ghost" to="/">返回处理台</Link>
          <StatusBadge value={document.status} />
          <StatusBadge value={document.policy_status} />
          <StatusBadge value={document.processing_stage} />
        </div>
      </section>

      <div className="agent-workspace">
        <div className="workspace-col transcript-col">
          <RunTranscript
            events={combinedAgentEvents}
            phaseEvents={currentAgentEvents}
            running={stream.running}
            agentStatus={agentStatus}
            hasStarted={hasStarted}
            onRun={startAgent}
            config={config}
            latestRun={latestRun}
            approvalNode={
              showApproval ? (
                <ApprovalCard
                  document={document}
                  approving={confirmMutation.isPending}
                  onApprove={() => runIdForConfirm && confirmMutation.mutate(runIdForConfirm)}
                  onReject={() => setConfirmOpen(true)}
                />
              ) : showHumanReview ? (
                <HumanReviewCard
                  document={document}
                  onConfirmNotDuplicate={() => confirmNotDuplicateMutation.mutate()}
                  onFocusField={(field) => {
                    setFocusField("");
                    window.setTimeout(() => setFocusField(field), 0);
                  }}
                  onRecheckPolicy={() => policyMutation.mutate()}
                  onEscalatePolicy={() => escalatePolicyMutation.mutate()}
                  onExplainException={() => {
                    const reason = window.prompt("请输入例外说明", "业务必要支出，申请例外审批") || "";
                    policyExceptionMutation.mutate(reason);
                  }}
                  onAbandon={() => abandonReviewMutation.mutate()}
                />
              ) : undefined
            }
            commandBar={
              <CommandBar
                disabled={stream.running}
                onRun={startAgent}
                onExplain={() => {
                  const rationale = latestRun?.public_rationale || "我会基于当前政策结论和行动计划解释判断依据。";
                  setLocalAgentEvents((items) => [...items, {type: "final_answer", goal: rationale}]);
                }}
                onRestart={restartConversation}
              />
            }
          />
        </div>

        <ArtifactPanel
          document={document}
          saving={saveMutation.isPending}
          matching={matchMutation.isPending}
          checkingPolicy={policyMutation.isPending}
          flash={flash}
          activeTarget={activeTarget}
          focusField={focusField}
          hiddenNoticeMessages={agentExplainedMessages}
          onSave={onSave}
          onRematch={() => matchMutation.mutate()}
          onRecheckPolicy={() => policyMutation.mutate()}
          onSetReimbursement={(payload) => reimbursementMutation.mutate(payload)}
          onContinueReimbursement={(info) => void continueReimbursement(info)}
          onConfirmNotDuplicate={() => confirmNotDuplicateMutation.mutate()}
          onEscalatePolicy={() => escalatePolicyMutation.mutate()}
          onExplainException={() => {
            const reason = window.prompt("请输入例外说明", "业务必要支出，申请例外审批") || "";
            policyExceptionMutation.mutate(reason);
          }}
          onAbandon={() => abandonReviewMutation.mutate()}
        />
      </div>

      <div className="review-tools-grid">
        <FieldTracePanel document={document} />
        <InvoiceVerifyPanel document={document} />
      </div>
      <ReviewWorkflowCard document={document} onChanged={invalidate} />

      <section className="panel" ref={evidenceRef}>
        <div className="section-head">
          <div className="agent-title">
            <AgentAvatar compact status="done" label="留痕" />
            <div>
              <h2>执行留痕</h2>
              <p className="muted">提交结果、截图证据与审计时间线。</p>
            </div>
          </div>
        </div>
        <div className="evidence-grid" aria-label="执行留痕">
          <div>
            <h3>自动化日志</h3>
            <div className="list">
              {(automationQuery.data || []).map((run) => (
                <article aria-label="自动化运行记录" className="log-row automation-log-card" key={run.id}>
                  <strong>{run.success ? "成功" : "失败"}</strong>
                  <small>{run.started_at}</small>
                  {screenshotUrl(run) && (
                    <button
                      aria-label="放大自动化截图"
                      className="screenshot-button"
                      type="button"
                      onClick={() => setEvidencePreview({src: screenshotUrl(run), title: "自动化截图证据"})}
                    >
                      <img className="screenshot-preview" src={screenshotUrl(run)} alt="自动化截图" />
                    </button>
                  )}
                  <ol className="automation-step-list">
                    {run.log.split("\n").filter(Boolean).map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ol>
                  <DetailDisclosure label="查看原始日志" detail={run.log} />
                </article>
              ))}
              {!automationQuery.data?.length && <EmptyState title="暂无自动化记录" />}
            </div>
          </div>
          <div>
            <h3>审计时间线</h3>
            <ol className="timeline">
              {(auditQuery.data || []).map((event) => (
                <li key={event.id}>
                  <strong>{event.title}</strong>
                  <small>{event.created_at} · {event.event_type}</small>
                  {Array.isArray(event.detail?.human_edits) && (event.detail.human_edits as Array<Record<string, unknown>>).length > 0 && (
                    <small className="audit-edit-diff">
                      {(event.detail.human_edits as Array<Record<string, unknown>>)
                        .filter((edit) => edit.risk_level === "high")
                        .map((edit) => `${edit.label || edit.field}: ${String(edit.before ?? "—")} → ${String(edit.after ?? "—")}`)
                        .join("；")}
                    </small>
                  )}
                </li>
              ))}
              {!auditQuery.data?.length && <EmptyState title="暂无审计记录" />}
            </ol>
          </div>
        </div>
      </section>

      <ConfirmDialog
        open={confirmOpen}
        title="确认提交报销单"
        description="该动作会调用浏览器填写并提交网页报销表单，属于不可逆的高影响动作。请确认字段、匹配和政策结论无误。"
        riskLevel={latestRun?.risk_level}
        snapshot={snapshot}
        plan={actionPlanQuery.data?.steps}
        confirming={confirmMutation.isPending}
        rejecting={rejectMutation.isPending}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => runIdForConfirm && confirmMutation.mutate(runIdForConfirm)}
        onReject={(reason) => runIdForConfirm && rejectMutation.mutate({runId: runIdForConfirm, reason})}
      />
      <Lightbox
        open={!!evidencePreview}
        src={evidencePreview?.src || ""}
        title={evidencePreview?.title || "自动化截图证据"}
        onClose={() => setEvidencePreview(null)}
      />
    </main>
  );
}
