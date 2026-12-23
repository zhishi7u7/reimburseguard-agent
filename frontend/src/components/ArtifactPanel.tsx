import {useEffect, useRef, useState, type CSSProperties} from "react";
import {zodResolver} from "@hookform/resolvers/zod";
import {useForm} from "react-hook-form";
import {z} from "zod";
import {CheckCircle2, CreditCard, ExternalLink, FileText, Image as ImageIcon, ReceiptText, RefreshCw, Save, Sparkles, UserRound, XCircle} from "lucide-react";
import {Button} from "./Button";
import {ConfidenceMeter} from "./ConfidenceMeter";
import {DetailDisclosure} from "./DetailDisclosure";
import {Lightbox} from "./Lightbox";
import {RiskPanel} from "./RiskPanel";
import {StatusBadge} from "./StatusBadge";
import type {DocumentRecord, ReimbursementInfo, ReimbursementMode} from "../types";

export const fieldSchema = z.object({
  document_type: z.string().min(1, "票据类型必填"),
  seller_name: z.string().min(1, "销售方/商户必填"),
  invoice_code: z.string().optional(),
  invoice_number: z.string().optional(),
  issue_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "日期格式为 YYYY-MM-DD"),
  buyer_name: z.string().optional(),
  buyer_tax_id: z.string().optional(),
  subtotal_amount: z.string().optional(),
  tax_amount: z.string().optional(),
  total_amount: z.string().min(1, "总金额必填"),
  category: z.string().min(1, "消费类别必填"),
  currency: z.string().optional(),
  payment_method: z.string().optional(),
  line_items: z.string().optional(),
  notes: z.string().optional()
});

export type FieldForm = z.infer<typeof fieldSchema>;

export function toFormValues(document: DocumentRecord): FieldForm {
  const fields = document.fields;
  return {
    document_type: fields.document_type || "",
    seller_name: fields.seller_name || "",
    invoice_code: fields.invoice_code || "",
    invoice_number: fields.invoice_number || "",
    issue_date: fields.issue_date || "",
    buyer_name: fields.buyer_name || "",
    buyer_tax_id: fields.buyer_tax_id || "",
    subtotal_amount: fields.subtotal_amount?.toString() || "",
    tax_amount: fields.tax_amount?.toString() || "",
    total_amount: fields.total_amount?.toString() || "",
    category: fields.category || "",
    currency: fields.currency || "CNY",
    payment_method: fields.payment_method || "",
    line_items: fields.line_items.map((item) => `${item.name} ${item.amount ?? ""}`.trim()).join("\n"),
    notes: fields.notes.join("\n")
  };
}

const FIELD_LABELS: Array<[keyof FieldForm, string]> = [
  ["document_type", "票据类型"],
  ["seller_name", "销售方/商户"],
  ["invoice_code", "发票代码"],
  ["invoice_number", "发票号码"],
  ["issue_date", "日期 YYYY-MM-DD"],
  ["buyer_name", "购买方"],
  ["buyer_tax_id", "税号"],
  ["subtotal_amount", "金额"],
  ["tax_amount", "税额"],
  ["total_amount", "总金额"],
  ["category", "消费类别"],
  ["currency", "币种"],
  ["payment_method", "支付方式"]
];

type FlashTarget = "snapshot" | "fields" | "match" | "policy";

type Props = {
  document: DocumentRecord;
  saving?: boolean;
  matching?: boolean;
  checkingPolicy?: boolean;
  flash?: {target: FlashTarget; nonce: number};
  activeTarget?: FlashTarget;
  focusField?: string;
  hiddenNoticeMessages?: string[];
  onSave(values: FieldForm, rerun: boolean): void;
  onRematch(): void;
  onRecheckPolicy(): void;
  onSetReimbursement?(payload: {mode?: Exclude<ReimbursementMode, "unset">; info?: ReimbursementInfo}): void;
  onContinueReimbursement?(info: ReimbursementInfo): void;
  onConfirmNotDuplicate?(): void;
  onEscalatePolicy?(): void;
  onExplainException?(): void;
  onAbandon?(): void;
};

function formatAmount(value: number | null | undefined) {
  return value == null ? "—" : `¥${value.toFixed(2)}`;
}

function sourceLabel(source: string) {
  if (source === "pending") return "待 OCR";
  if (source === "ocr_ready") return "OCR 已完成";
  if (source.includes("llm")) return "AI 抽取";
  if (source.includes("rules-after")) return "AI 兜底";
  if (source.includes("rules")) return "规则兜底";
  return "混合抽取";
}

function isImageFile(filename: string) {
  return /\.(png|jpe?g|webp|gif|bmp)$/i.test(filename);
}

function isPdfFile(filename: string) {
  return /\.pdf$/i.test(filename);
}

function isTextFile(filename: string) {
  return /\.(txt|md|csv)$/i.test(filename);
}

function averageConfidence(confidence: Record<string, number>) {
  const values = Object.values(confidence).filter((value) => Number.isFinite(value));
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function reimbursementModeLabel(mode: string) {
  if (mode === "corporate") return "企业卡核销";
  if (mode === "personal") return "个人垫付";
  return "待判定";
}

function reimbursementInfoOf(document: DocumentRecord): ReimbursementInfo {
  return {
    reimburser_name: document.reimbursement_info?.reimburser_name || "",
    payee_account: document.reimbursement_info?.payee_account || "",
    payee_bank: document.reimbursement_info?.payee_bank || ""
  };
}

function reimbursementInfoComplete(info: ReimbursementInfo) {
  return Boolean(info.reimburser_name.trim() && info.payee_account.trim() && info.payee_bank.trim());
}

function hasDuplicateSignal(document: DocumentRecord) {
  const policy = document.policy_result || {};
  const policyText = [
    ...(policy.blockers || []),
    ...(policy.warnings || []),
    ...(policy.explanations || [])
  ].join(" ");
  return Boolean(document.duplicate_of) || /重复|疑似重复|历史记录/.test(policyText);
}

function needsManualPolicyFollowUp(document: DocumentRecord) {
  if (["abandoned", "submitted"].includes(document.status) || ["abandoned", "submitted"].includes(document.processing_stage)) {
    return false;
  }
  return document.processing_stage === "needs_human_review" || document.policy_status === "blocked" || hasDuplicateSignal(document);
}

export function ArtifactPanel({
  document,
  saving,
  matching,
  checkingPolicy,
  flash,
  activeTarget,
  focusField,
  hiddenNoticeMessages = [],
  onSave,
  onRematch,
  onRecheckPolicy,
  onSetReimbursement,
  onContinueReimbursement,
  onConfirmNotDuplicate,
  onEscalatePolicy,
  onExplainException,
  onAbandon
}: Props) {
  const [originalOpen, setOriginalOpen] = useState(false);
  const [reimbursementInfo, setReimbursementInfo] = useState<ReimbursementInfo>(() => reimbursementInfoOf(document));
  const fieldsRef = useRef<HTMLElement | null>(null);
  const matchRef = useRef<HTMLElement | null>(null);
  const policyRef = useRef<HTMLElement | null>(null);
  const form = useForm<FieldForm>({resolver: zodResolver(fieldSchema), defaultValues: toFormValues(document)});
  useEffect(() => {
    form.reset(toFormValues(document));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [document.id, document.fields]);

  const lowFields = new Set(document.low_confidence_fields || []);
  const flashClass = (target: FlashTarget) => (flash?.target === target ? "is-flash" : "");
  const activeClass = (target: FlashTarget) => (activeTarget === target ? "is-active-target" : "");
  const flashKey = (target: FlashTarget) => (flash?.target === target ? `${target}-${flash.nonce}` : target);
  const match = document.match_result;
  const policy = document.policy_result;
  const reimbursementMode = document.reimbursement_mode || "unset";
  const reimbursementModeSource = document.reimbursement_mode_source || "auto";
  const reimbursementModePending = reimbursementModeSource === "auto" && reimbursementMode === "unset";
  const reimbursementReady = reimbursementInfoComplete(reimbursementInfo);
  const originalUrl = `/api/documents/${document.id}/original`;
  const imagePreview = isImageFile(document.filename);
  const pdfPreview = isPdfFile(document.filename);
  const textPreview = isTextFile(document.filename);
  const isFieldPending = document.extraction_source === "pending" || document.extraction_source === "ocr_ready" || document.processing_stage === "uploaded";
  const overallConfidence = Math.round(averageConfidence(document.field_confidence) * 100);
  const confidenceStyle = {"--confidence": `${overallConfidence}%`} as CSSProperties;
  const facts = [
    ["日期", document.fields.issue_date || "—"],
    ["类别", document.fields.category || "—"],
    ["发票号", document.fields.invoice_number || "—"],
    ["支付", document.fields.payment_method || "—"]
  ];
  const hiddenMessages = new Set(hiddenNoticeMessages.filter(Boolean));
  const systemNotices = Array.from(
    new Map(
      (document.system_notices || [])
        .filter((notice) => !hiddenMessages.has(notice.message))
        .map((notice) => [notice.message, notice])
    ).values()
  );
  const manualPolicyFollowUp = needsManualPolicyFollowUp(document);
  const duplicateSignal = hasDuplicateSignal(document);
  useEffect(() => {
    setReimbursementInfo(reimbursementInfoOf(document));
  }, [document.id, document.reimbursement_info]);
  useEffect(() => {
    const ref = activeTarget === "fields" ? fieldsRef : activeTarget === "match" ? matchRef : activeTarget === "policy" ? policyRef : null;
    ref?.current?.scrollIntoView?.({block: "nearest", behavior: "smooth"});
  }, [activeTarget]);

  useEffect(() => {
    if (!focusField) return;
    const input = fieldsRef.current?.querySelector<HTMLInputElement | HTMLTextAreaElement>(`[name="${focusField}"]`);
    input?.scrollIntoView?.({block: "center", behavior: "smooth"});
    input?.focus();
    input?.classList.add("is-focus-pulse");
    const timeout = window.setTimeout(() => input?.classList.remove("is-focus-pulse"), 1400);
    return () => window.clearTimeout(timeout);
  }, [focusField]);

  const activeBadge = (target: FlashTarget) =>
    activeTarget === target ? <span className="active-target-badge">Agent 正在更新此处…</span> : null;
  const validationBadges = () => {
    if (isFieldPending) {
      return <span className={`pill ${activeTarget === "fields" ? "warn" : ""}`}>{activeTarget === "fields" ? "字段理解中" : "等待 Agent 理解字段"}</span>;
    }
    return (
      <>
        {document.validation.errors.map((item) => <span className="pill danger" key={item}>{item}</span>)}
        {document.validation.warnings.map((item) => <span className="pill warn" key={item}>{item}</span>)}
        {document.validation.valid && <span className="pill ok">校验通过</span>}
      </>
    );
  };
  const setMode = (mode: Exclude<ReimbursementMode, "unset">) => {
    onSetReimbursement?.({mode});
  };
  const saveReimbursementInfo = (info: ReimbursementInfo) => {
    setReimbursementInfo(info);
    onSetReimbursement?.({info});
  };
  const continuePersonalReimbursement = () => {
    saveReimbursementInfo(reimbursementInfo);
    onContinueReimbursement?.(reimbursementInfo);
  };

  return (
    <div className="workspace-col artifact-col" aria-label="被处理的票据制品">
      <section
        aria-label="票据快照"
        className={`artifact-card snapshot-card ${flashClass("snapshot")} ${activeClass("snapshot")}`}
        key={flashKey("snapshot")}
        role="region"
      >
        <div className="section-head">
          <div>
            <h3>票据快照</h3>
            <p className="muted">Agent 正在处理的对象，随动作实时更新。</p>
          </div>
          <div className="actions">
            <span className={`source-badge source-${document.extraction_source === "pending" || document.extraction_source === "ocr_ready" ? "pending" : document.extraction_source.includes("llm") ? "ai" : "rules"}`}>
              {sourceLabel(document.extraction_source)}
            </span>
            <StatusBadge value={document.status} />
            <StatusBadge value={document.policy_status} />
          </div>
        </div>
        <div className="snapshot-hero">
          <button
            aria-label="查看原始票据大图"
            className="original-preview"
            type="button"
            onClick={() => setOriginalOpen(true)}
          >
            {imagePreview ? (
              <img src={originalUrl} alt="原始票据缩略图" />
            ) : pdfPreview ? (
              <iframe className="original-pdf-preview" src={originalUrl} title="原始票据 PDF 预览" />
            ) : textPreview && document.ocr_text ? (
              <span className="original-text-preview">
                <FileText size={24} />
                <strong>{document.filename}</strong>
                <pre>{document.ocr_text}</pre>
              </span>
            ) : (
              <span className="original-file">
                <FileText size={30} />
                <small>{document.filename}</small>
              </span>
            )}
            <span className="preview-cue">
              {imagePreview ? <ImageIcon size={14} /> : <FileText size={14} />}
              打开原件
            </span>
          </button>
          {isFieldPending ? (
            <div className="snapshot-unread">
              <ReceiptText size={22} />
              <strong>OCR 已就绪，等待 Agent 理解字段</strong>
              <p>上传阶段已经提取原文；去左侧点「让 Agent 处理」开始字段理解、匹配与政策校验。</p>
            </div>
          ) : (
            <>
              <div className="snapshot-main">
                <div className="snapshot-type">
                  <ReceiptText size={18} />
                  <span>{document.fields.document_type || "票据"}</span>
                </div>
                <strong className="snapshot-merchant">{document.fields.seller_name || "待识别商户"}</strong>
                <div className="snapshot-amount">{formatAmount(document.fields.total_amount)}</div>
                <dl className="fact-grid">
                  {facts.map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              </div>
              <div className="confidence-ring" style={confidenceStyle}>
                <span>{overallConfidence}%</span>
                <small>整体置信度</small>
              </div>
            </>
          )}
        </div>
        {document.low_confidence_fields.length > 0 && (
          <div className="snapshot-review-cue">
            对照原件核对：{document.low_confidence_fields.map((field) => FIELD_LABELS.find(([name]) => name === field)?.[1] || field).join("、")}
          </div>
        )}
        <DetailDisclosure label="查看 OCR 原文" detail={document.ocr_text || "上传阶段尚未提取到 OCR 文本"} />
        {systemNotices.length > 0 && (
          <div className="notice-list">
            {systemNotices.map((notice, index) => (
              <div className={`notice notice-${notice.level}`} key={`${notice.message}-${index}`}>
                <strong>{notice.message}</strong>
                <DetailDisclosure detail={notice.technical_detail} />
              </div>
            ))}
          </div>
        )}
        <Lightbox
          open={originalOpen}
          src={originalUrl}
          filename={document.filename}
          textContent={textPreview ? document.ocr_text : undefined}
          title="原始票据"
          onClose={() => setOriginalOpen(false)}
        />
      </section>

      <section aria-label="报销模式" className="artifact-card reimbursement-card" role="region">
        <div className="section-head">
          <div>
            <h3>报销模式</h3>
            <p className="muted">企业卡消费走核销；个人垫付走收款报销。</p>
          </div>
          {reimbursementModePending ? (
            <button
              aria-label="Agent 自动判定报销模式"
              className="source-badge source-pending mode-auto-action"
              type="button"
              onClick={onRematch}
            >
              <Sparkles size={14} /> Agent 自动判定
            </button>
          ) : (
            <span className={`source-badge source-${reimbursementModeSource === "manual" ? "ai" : "pending"}`}>
              {reimbursementModeSource === "manual" ? "人工指定" : "Agent 已判定"}
            </span>
          )}
        </div>
        <div className="mode-segment" aria-label="报销模式选择">
          <button
            aria-pressed={reimbursementMode === "corporate"}
            className={reimbursementMode === "corporate" ? "is-selected" : ""}
            type="button"
            onClick={() => setMode("corporate")}
          >
            <CreditCard size={16} /> 企业卡核销
          </button>
          <button
            aria-pressed={reimbursementMode === "personal"}
            className={reimbursementMode === "personal" ? "is-selected" : ""}
            type="button"
            onClick={() => setMode("personal")}
          >
            <UserRound size={16} /> 个人垫付
          </button>
        </div>
        <p className="mode-explain">
          当前：{reimbursementModeLabel(reimbursementMode)}
          {reimbursementMode === "corporate" ? "，提交前必须匹配企业卡流水。" : ""}
          {reimbursementMode === "personal" ? "，无需匹配企业卡流水，但必须补齐收款信息。" : ""}
        </p>
        {reimbursementMode === "personal" && (
          <>
            <div className="reimbursement-info-grid">
              <label className="field">
                <span>报销人姓名</span>
                <input
                  value={reimbursementInfo.reimburser_name}
                  onChange={(event) => setReimbursementInfo({...reimbursementInfo, reimburser_name: event.currentTarget.value})}
                  onBlur={(event) => saveReimbursementInfo({...reimbursementInfo, reimburser_name: event.currentTarget.value})}
                />
              </label>
              <label className="field">
                <span>收款账户号</span>
                <input
                  value={reimbursementInfo.payee_account}
                  onChange={(event) => setReimbursementInfo({...reimbursementInfo, payee_account: event.currentTarget.value})}
                  onBlur={(event) => saveReimbursementInfo({...reimbursementInfo, payee_account: event.currentTarget.value})}
                />
              </label>
              <label className="field">
                <span>开户行·渠道</span>
                <input
                  value={reimbursementInfo.payee_bank}
                  onChange={(event) => setReimbursementInfo({...reimbursementInfo, payee_bank: event.currentTarget.value})}
                  onBlur={(event) => saveReimbursementInfo({...reimbursementInfo, payee_bank: event.currentTarget.value})}
                />
              </label>
            </div>
            <div className="reimbursement-actions">
              <Button
                variant="secondary"
                icon={<Sparkles size={15} />}
                disabled={!reimbursementReady || !onContinueReimbursement}
                onClick={continuePersonalReimbursement}
              >
                保存收款信息并继续
              </Button>
              {!reimbursementReady && <span className="muted">补齐报销人、账户和开户行/渠道后继续。</span>}
            </div>
          </>
        )}
      </section>

      <section
        aria-label="结构化字段"
        className={`artifact-card ${flashClass("fields")} ${activeClass("fields")}`}
        key={flashKey("fields")}
        ref={fieldsRef}
        role="region"
      >
        <div className="section-head">
          <h3>结构化字段</h3>
          <div className="actions">
            {activeBadge("fields")}
            <Button variant="ghost" icon={<Save size={15} />} loading={saving} onClick={form.handleSubmit((values) => onSave(values, false))}>
              仅保存
            </Button>
            <Button variant="secondary" icon={<Sparkles size={15} />} loading={saving} onClick={form.handleSubmit((values) => onSave(values, true))}>
              保存并让 Agent 重新评估
            </Button>
          </div>
        </div>
        <form className="field-grid">
          {FIELD_LABELS.map(([name, label]) => (
            <label className={`field ${lowFields.has(name) ? "is-low" : ""}`} key={name}>
              <span>{label}{lowFields.has(name) && <small className="muted">（低置信度，建议确认）</small>}</span>
              <input {...form.register(name)} />
              {form.formState.errors[name] && <span className="field-error">{form.formState.errors[name]?.message}</span>}
            </label>
          ))}
          <label className="field field-full">
            <span>明细</span>
            <textarea {...form.register("line_items")} />
          </label>
          <label className="field field-full">
            <span>备注</span>
            <textarea {...form.register("notes")} />
          </label>
          <div className="checks field-full">
            {validationBadges()}
          </div>
        </form>
      </section>

      <section
        aria-label="交易匹配"
        className={`artifact-card ${flashClass("match")} ${activeClass("match")}`}
        key={flashKey("match")}
        ref={matchRef}
        role="region"
      >
        <div className="section-head">
          <h3>交易匹配</h3>
          <div className="actions">
            {activeBadge("match")}
            <Button variant="ghost" icon={<RefreshCw size={15} />} loading={matching} onClick={onRematch}>重新匹配</Button>
          </div>
        </div>
        <div className="policy-box">
          {reimbursementMode === "personal" ? (
            <span className="pill ok">个人垫付无需匹配企业卡交易</span>
          ) : match?.matched ? (
            <span className="pill ok">已匹配 {document.matched_transaction_id}</span>
          ) : (
            <span className="pill warn">尚未匹配企业卡交易</span>
          )}
          {match?.score !== undefined && <span className="pill">匹配分数 {Math.round(Number(match.score) * 100)}%</span>}
          {match?.transaction && (
            <span className="pill">
              {match.transaction.merchant} · {match.transaction.transaction_date} · {match.transaction.amount}
            </span>
          )}
          {(match?.reasons || []).map((item) => <span className="pill" key={item}>{item}</span>)}
        </div>
      </section>

      <section
        aria-label="政策校验"
        className={`artifact-card ${flashClass("policy")} ${activeClass("policy")}`}
        key={flashKey("policy")}
        ref={policyRef}
        role="region"
      >
        <div className="section-head">
          <h3>政策校验</h3>
          <div className="actions">
            {activeBadge("policy")}
            <Button variant="ghost" icon={<RefreshCw size={15} />} loading={checkingPolicy} onClick={onRecheckPolicy}>重新校验</Button>
          </div>
        </div>
        <div className="policy-box">
          {(policy?.blockers || []).map((item) => <span className="pill danger" key={item}>{item}</span>)}
          {(policy?.warnings || []).map((item) => <span className="pill warn" key={item}>{item}</span>)}
          {(policy?.explanations || []).map((item) => <span className="pill ok" key={item}>{item}</span>)}
          {!policy?.status && <span className="pill warn">尚未执行政策校验</span>}
        </div>
        {manualPolicyFollowUp && (
          <div className="policy-followup">
            <div>
              <strong>需要人工处理</strong>
              <p>
                {duplicateSignal
                  ? "Agent 已暂停自动提交。请核对历史记录，确认不是重复报销后再继续，或转交审批留痕。"
                  : "Agent 已暂停自动提交。请核对政策风险，补充说明或转交审批后再继续。"}
              </p>
            </div>
            <div className="policy-followup-actions">
              {document.duplicate_of && (
                <a className="btn btn-ghost" href={`/documents/${document.duplicate_of}`} target="_blank" rel="noreferrer">
                  <ExternalLink size={14} /> <span>查看原记录</span>
                </a>
              )}
              {duplicateSignal && onConfirmNotDuplicate && (
                <Button variant="secondary" icon={<CheckCircle2 size={15} />} onClick={onConfirmNotDuplicate}>
                  确认非重复
                </Button>
              )}
              {onEscalatePolicy && (
                <Button variant="ghost" icon={<ExternalLink size={15} />} onClick={onEscalatePolicy}>
                  转交审批
                </Button>
              )}
              {onExplainException && (
                <Button variant="ghost" icon={<CheckCircle2 size={15} />} onClick={onExplainException}>
                  说明例外
                </Button>
              )}
              {onAbandon && (
                <Button variant="ghost" icon={<XCircle size={15} />} onClick={onAbandon}>
                  放弃本张
                </Button>
              )}
            </div>
          </div>
        )}
      </section>

      <RiskPanel document={document} />

      <section className="artifact-card">
        <h3>字段置信度</h3>
        <div className="confidence-list">
          {Object.entries(document.field_confidence).map(([key, value]) => (
            <ConfidenceMeter key={key} label={key} value={value} low={lowFields.has(key)} />
          ))}
        </div>
      </section>
    </div>
  );
}
