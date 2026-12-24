import {useMemo, useState} from "react";
import {Link, useNavigate} from "react-router-dom";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Bot, ChevronDown, Cpu, Download, Inbox, Play, RefreshCw, Search, SlidersHorizontal, Trash2, TrendingUp} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {DocumentRecord, TransactionRecord} from "../types";
import {Button} from "../components/Button";
import {EmptyState} from "../components/EmptyState";
import {FileDropzone} from "../components/FileDropzone";
import {GlassSelect} from "../components/GlassSelect";
import {Skeleton} from "../components/Skeleton";
import {StatusBadge} from "../components/StatusBadge";
import {useToast} from "../components/ToastProvider";

type SortKey = "date_desc" | "date_asc" | "amount_desc" | "amount_asc";

const STAGE_LABELS: Record<string, string> = {
  uploaded: "待 Agent 理解字段",
  extracted: "已识别待判断",
  needs_human_review: "需人工复核",
  auto_ready: "可自动提交",
  blocked: "已拦截",
  submitted: "已提交",
  abandoned: "已放弃"
};

function totalAmount(doc: DocumentRecord) {
  return doc.fields.total_amount ?? 0;
}

function displayAmount(doc: DocumentRecord) {
  return doc.fields.total_amount == null ? "—" : doc.fields.total_amount.toFixed(2);
}

function stageLabel(stage: string) {
  return STAGE_LABELS[stage] || stage || "待处理";
}

function sortDocuments(items: DocumentRecord[], sort: SortKey) {
  return [...items].sort((a, b) => {
    if (sort === "date_asc") return a.created_at.localeCompare(b.created_at);
    if (sort === "amount_desc") return totalAmount(b) - totalAmount(a);
    if (sort === "amount_asc") return totalAmount(a) - totalAmount(b);
    return b.created_at.localeCompare(a.created_at);
  });
}

export function Dashboard() {
  const navigate = useNavigate();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [policy, setPolicy] = useState("all");
  const [riskLevel, setRiskLevel] = useState("all");
  const [reviewStatus, setReviewStatus] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState<SortKey>("date_desc");
  const [showDemo, setShowDemo] = useState(false);
  const [showMore, setShowMore] = useState(false);
  const [recentlyImportedIds, setRecentlyImportedIds] = useState<Set<string>>(new Set());
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadStage, setUploadStage] = useState<"idle" | "uploading" | "processing" | "done">("idle");

  const dashboard = useQuery({queryKey: ["dashboard"], queryFn: api.dashboard});
  const recentAudit = useQuery({queryKey: ["recent-audit"], queryFn: api.recentAudit});
  const documents = useQuery({queryKey: ["documents"], queryFn: api.documents});
  const transactions = useQuery({queryKey: ["transactions"], queryFn: api.transactions});
  const trends = useQuery({
    queryKey: ["dashboard-trends", 14],
    queryFn: () => (typeof api.dashboardTrends === "function" ? api.dashboardTrends(14) : Promise.resolve({days: 14, items: []})),
    enabled: showMore
  });
  const llmUsage = useQuery({
    queryKey: ["llm-usage"],
    queryFn: () => (typeof api.llmUsage === "function" ? api.llmUsage() : Promise.resolve(null)),
    enabled: showMore
  });

  const invalidate = () => {
    queryClient.invalidateQueries({queryKey: ["dashboard"]});
    queryClient.invalidateQueries({queryKey: ["recent-audit"]});
    queryClient.invalidateQueries({queryKey: ["documents"]});
    queryClient.invalidateQueries({queryKey: ["transactions"]});
  };

  const uploadMutation = useMutation({
    mutationFn: async (files: File[]) => {
      setUploadStage("uploading");
      setUploadProgress(1);
      const onProgress = (progress: number) => {
        setUploadProgress(progress);
      };
      if (files.length === 1) return {documents: [await api.uploadDocument(files[0], onProgress)], single: true};
      const payload = await api.uploadBatch(files, onProgress);
      return {...payload, single: false};
    },
    onSuccess: (payload) => {
      setUploadStage("done");
      setUploadProgress(100);
      invalidate();
      setRecentlyImportedIds(new Set(payload.documents.map((doc) => doc.id)));
      if (payload.single) {
        toast.success("已上传并完成 OCR，进入工作台后点击按钮让 Agent 理解字段");
      } else {
        toast.success(`已上传 ${payload.documents.length} 张票据并完成 OCR，进入工作台后点击按钮让 Agent 理解字段`);
      }
    },
    onError: (error) => {
      setUploadStage("idle");
      setUploadProgress(0);
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const seedMutation = useMutation({
    mutationFn: api.seedTransactions,
    onSuccess: () => {
      invalidate();
      toast.success("企业卡交易池已更新");
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const inboxMutation = useMutation({
    mutationFn: api.inboxIntake,
    onSuccess: (payload) => {
      setRecentlyImportedIds(new Set(payload.documents.map((doc) => doc.id)));
      invalidate();
      toast.success(`收件箱采集 ${payload.documents.length} 张票据`);
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const resetMutation = useMutation({
    mutationFn: api.resetDemo,
    onSuccess: () => {
      setRecentlyImportedIds(new Set());
      invalidate();
      toast.success("演示数据已重置，可以重新开始现场演示");
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const filteredDocuments = useMemo(() => {
    const lower = query.trim().toLowerCase();
    const base = documents.data || [];
    return sortDocuments(
      base.filter((doc) => {
        const text = `${doc.fields.seller_name} ${doc.filename} ${doc.fields.invoice_number || ""} ${doc.employee_id || ""}`.toLowerCase();
        const matchText = !lower || text.includes(lower);
        const matchPolicy = policy === "all" || doc.policy_status === policy;
        const risk = doc.risk_result || doc.policy_result?.risk_result;
        const level = risk?.risk_level || "";
        const matchRisk = riskLevel === "all" || level === riskLevel || (riskLevel === "none" && !level);
        const matchReview = reviewStatus === "all" || (doc.review_status || "open") === reviewStatus;
        const created = (doc.created_at || "").slice(0, 10);
        const matchFrom = !dateFrom || !created || created >= dateFrom;
        const matchTo = !dateTo || !created || created <= dateTo;
        return matchText && matchPolicy && matchRisk && matchReview && matchFrom && matchTo;
      }),
      sort
    );
  }, [documents.data, dateFrom, dateTo, policy, query, reviewStatus, riskLevel, sort]);
  const exportParams = useMemo(() => ({
    q: query.trim(),
    policy_status: policy === "all" ? "" : policy,
    risk_level: riskLevel === "all" ? "" : riskLevel,
    review_status: reviewStatus === "all" ? "" : reviewStatus,
    date_from: dateFrom,
    date_to: dateTo
  }), [dateFrom, dateTo, policy, query, reviewStatus, riskLevel]);
  const exportDocumentsUrl = (format: "csv" | "xlsx") =>
    typeof api.exportDocumentsUrl === "function"
      ? api.exportDocumentsUrl(exportParams, format)
      : `/api/exports/documents?format=${format}`;
  const riskDistribution = dashboard.data?.risk_distribution || {low: 0, medium: 0, high: 0};
  const riskTotal = Math.max(1, riskDistribution.low + riskDistribution.medium + riskDistribution.high);

  return (
    <main className="workspace">
      <section className="panel upload-hero">
        <div className="section-head">
          <div>
            <h1>上传票据</h1>
            <p className="lead">上传时先完成 OCR 入队，再由 Agent 理解字段、匹配、校验与提交。</p>
          </div>
          <div className="actions">
            <Button variant="ghost" icon={<ChevronDown size={16} />} onClick={() => setShowDemo((value) => !value)}>
              演示数据
            </Button>
            <Button variant="ghost" icon={<ChevronDown size={16} />} onClick={() => setShowMore((value) => !value)}>
              查看更多数据
            </Button>
          </div>
        </div>
        <FileDropzone
          uploading={uploadMutation.isPending}
          uploadProgress={uploadProgress}
          uploadStage={uploadStage}
          onFiles={(files) => uploadMutation.mutate(files)}
        />
      </section>

      {showDemo && (
        <section className="panel compact-panel" aria-label="演示数据">
          <div className="section-head">
            <h2>演示数据</h2>
            <div className="actions">
              <Button
                variant="secondary"
                icon={<RefreshCw size={16} />}
                loading={seedMutation.isPending}
                onClick={() => seedMutation.mutate()}
              >
                生成交易池
              </Button>
              <Button
                variant="secondary"
                icon={<Inbox size={16} />}
                loading={inboxMutation.isPending}
                onClick={() => inboxMutation.mutate()}
              >
                收件箱采集
              </Button>
              <Button
                variant="danger"
                icon={<Trash2 size={16} />}
                loading={resetMutation.isPending}
                onClick={() => {
                  if (window.confirm("确认清空本轮演示产生的票据、审计和自动化记录？交易池和政策规则会保留。")) {
                    resetMutation.mutate();
                  }
                }}
              >
                重置演示数据
              </Button>
            </div>
          </div>
          <div className="list">
            {(transactions.data || []).map((tx: TransactionRecord) => (
              <div className="row" key={tx.id}>
                <span className="row-main">
                  <strong>{tx.merchant}</strong>
                  <small>{tx.transaction_date} · {tx.category} · {tx.cardholder} · {tx.status}</small>
                </span>
                <b>{tx.amount.toFixed(2)}</b>
              </div>
            ))}
            {transactions.isLoading && <Skeleton rows={4} />}
            {!transactions.isLoading && !transactions.data?.length && <EmptyState title="暂无交易，点击生成交易池" />}
          </div>
        </section>
      )}

      <section className="panel queue-panel">
        <div className="section-head">
          <h2>票据队列</h2>
          <div className="actions">
            <span className="status">{filteredDocuments.length}</span>
            <a className="btn btn-ghost btn-inline" href={exportDocumentsUrl("csv")} download>
              <Download size={14} /> 导出 CSV
            </a>
            <a className="btn btn-ghost btn-inline" href={exportDocumentsUrl("xlsx")} download>
              <Download size={14} /> 导出 Excel
            </a>
          </div>
        </div>
        <div className="filters">
          <div className="filter-field">
            <span className="muted"><Search size={14} /> 搜索</span>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="商户或文件名" />
          </div>
          <div className="filter-field">
            <span className="muted"><SlidersHorizontal size={14} /> 政策</span>
            <GlassSelect
              ariaLabel="政策"
              value={policy}
              onChange={setPolicy}
              options={[
                {value: "all", label: "全部"},
                {value: "pass", label: "通过"},
                {value: "warning", label: "警告"},
                {value: "blocked", label: "拦截"},
                {value: "unchecked", label: "未校验"}
              ]}
            />
          </div>
          <div className="filter-field">
            <span className="muted">排序</span>
            <GlassSelect
              ariaLabel="排序"
              value={sort}
              onChange={(value) => setSort(value as SortKey)}
              options={[
                {value: "date_desc", label: "最新优先"},
                {value: "date_asc", label: "最早优先"},
                {value: "amount_desc", label: "金额从高到低"},
                {value: "amount_asc", label: "金额从低到高"}
              ]}
            />
          </div>
          <div className="filter-field">
            <span className="muted">风险等级</span>
            <GlassSelect
              ariaLabel="风险等级"
              value={riskLevel}
              onChange={setRiskLevel}
              options={[
                {value: "all", label: "全部"},
                {value: "high", label: "高风险"},
                {value: "medium", label: "中风险"},
                {value: "low", label: "低风险"},
                {value: "none", label: "未评估"}
              ]}
            />
          </div>
          <div className="filter-field">
            <span className="muted">复核状态</span>
            <GlassSelect
              ariaLabel="复核状态"
              value={reviewStatus}
              onChange={setReviewStatus}
              options={[
                {value: "all", label: "全部"},
                {value: "open", label: "待处理"},
                {value: "claimed", label: "已认领"},
                {value: "assigned", label: "已指派"},
                {value: "waiting_employee", label: "待员工补充"},
                {value: "appealing", label: "申诉中"},
                {value: "resolved", label: "已处理"},
                {value: "rejected", label: "已退回"}
              ]}
            />
          </div>
          <div className="filter-field">
            <span className="muted">开始日期</span>
            <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} />
          </div>
          <div className="filter-field">
            <span className="muted">结束日期</span>
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
          </div>
        </div>
        <div className="list">
          {documents.isLoading && <Skeleton rows={5} />}
          {filteredDocuments.map((doc) => {
            const justImported = recentlyImportedIds.has(doc.id);
            return (
              <div className={`row ${justImported ? "is-new-import" : ""}`} key={doc.id}>
                <Link className="row-main" to={`/documents/${doc.id}`}>
                  <strong>{doc.fields.seller_name || doc.filename}</strong>
                  <small>
                    {doc.created_at} · {doc.source_channel} · {stageLabel(doc.processing_stage)} · {displayAmount(doc)}
                  </small>
                </Link>
                <div className="actions">
                  {justImported && <span className="pill just-imported">刚导入</span>}
                  <StatusBadge value={doc.policy_status} />
                  <Button
                    variant="ghost"
                    icon={<Play size={15} />}
                    onClick={() => navigate(`/documents/${doc.id}`)}
                  >
                    {doc.processing_stage === "uploaded" ? "打开并让 Agent 理解" : "打开工作台"}
                  </Button>
                </div>
              </div>
            );
          })}
          {!documents.isLoading && filteredDocuments.length === 0 && <EmptyState title="暂无匹配票据" />}
        </div>
      </section>

      {dashboard.isLoading ? (
        <section className="metric-grid"><Skeleton rows={4} /></section>
      ) : (
        <section className="metric-grid">
          <div className="metric"><small>总票据</small><strong>{dashboard.data?.total_documents ?? 0}</strong></div>
          <div className="metric" title="交给 Agent 处理的票据中，自动到可提交/已提交的占比">
            <small>Agent 成功率</small>
            <strong>
              {dashboard.data?.agent_success_rate == null
                ? "—"
                : `${Math.round(dashboard.data.agent_success_rate * 100)}%`}
            </strong>
          </div>
          <div className="metric"><small>异常票据</small><strong>{(dashboard.data?.blocked_count || 0) + (dashboard.data?.needs_review_count || 0)}</strong></div>
          <div className="metric risk-metric" title="风险分达到阈值或命中风险拦截项的票据数量">
            <small>风险拦截</small>
            <strong>{dashboard.data?.risk_intercepted_count ?? riskDistribution.high}</strong>
          </div>
          <div className="metric"><small>节省时间</small><strong>{dashboard.data?.estimated_minutes_saved ?? 0} 分钟</strong></div>
        </section>
      )}

      {showMore && (
        <div className="operations-stack">
          <div className="grid-two">
            <section className="panel">
              <h2>处理漏斗</h2>
              <div className="funnel">
                {["uploaded", "extracted", "matched", "policy_checked", "submitted"].map((key) => (
                  <div key={key}><span>{key}</span><b>{dashboard.data?.funnel?.[key] ?? 0}</b></div>
                ))}
              </div>
            </section>
            <section className="panel">
              <h2>支出分类</h2>
              <div className="list">
                {Object.entries(dashboard.data?.category_spend || {}).map(([category, amount]) => (
                  <div className="spend-row" key={category}><span>{category}</span><b>{amount.toFixed(2)}</b></div>
                ))}
                {!Object.keys(dashboard.data?.category_spend || {}).length && <EmptyState title="暂无分类数据" />}
              </div>
            </section>
          </div>

          <div className="grid-two">
            <section className="panel risk-distribution-panel">
              <div className="section-head">
                <div>
                  <h2>风险分布</h2>
                  <p className="muted">按当前风险分档统计全部票据，阈值由生效政策配置。</p>
                </div>
                <span className="pill">{riskDistribution.high} 高风险</span>
              </div>
              <div className="risk-dist-bars">
                {([
                  ["high", "高风险 70–100", "var(--danger)"],
                  ["medium", "中风险 40–69", "var(--warn)"],
                  ["low", "低风险 0–39", "var(--accent)"]
                ] as const).map(([key, label, color]) => (
                  <div className="risk-dist-row" key={key}>
                    <span>{label}</span>
                    <div className="risk-dist-track"><i style={{width: `${Math.round((riskDistribution[key] / riskTotal) * 100)}%`, background: color}} /></div>
                    <b>{riskDistribution[key]}</b>
                  </div>
                ))}
              </div>
            </section>
            <section className="panel risk-stats-panel">
              <h2>拦截统计</h2>
              <p className="muted">命中风险检查项次数与政策条款命中排行。</p>
              <div className="list">
                {(dashboard.data?.risk_triggered_checks || []).slice(0, 6).map((item) => (
                  <div className="spend-row" key={item.key}><span>{item.title} <code>{item.key}</code></span><b>{item.count}</b></div>
                ))}
                {!(dashboard.data?.risk_triggered_checks || []).length && <EmptyState title="暂无风险命中记录" />}
              </div>
            </section>
          </div>

          <div className="grid-two">
            <section className="panel trend-panel">
              <div className="section-head">
                <div>
                  <h2><TrendingUp size={18} /> 近 14 天运营趋势</h2>
                  <p className="muted">每日上传、拦截、转复核、提交与人工介入次数。</p>
                </div>
              </div>
              <div className="trend-bars" aria-label="近 14 天运营趋势图">
                {(trends.data?.items || []).map((point) => {
                  const maxUploads = Math.max(1, ...((trends.data?.items || []).map((item) => Number(item.uploads || 0))));
                  const height = Math.max(4, Math.round((Number(point.uploads || 0) / maxUploads) * 90));
                  return (
                    <div className="trend-col" key={String(point.date)} title={`${point.date}：上传 ${point.uploads}，拦截 ${point.blocked}，复核 ${point.review}，提交 ${point.submitted}`}>
                      <span className="trend-upload" style={{height}} />
                      <span className="trend-blocked" style={{height: Math.max(2, Math.round((Number(point.blocked || 0) / maxUploads) * 90))}} />
                      <small>{String(point.date).slice(5)}</small>
                    </div>
                  );
                })}
              </div>
              <p className="muted">柱高：上传量；深色叠层：拦截量。共 {trends.data?.items?.length || 0} 天。</p>
            </section>
            <section className="panel llm-usage-panel">
              <div className="section-head">
                <div>
                  <h2><Cpu size={18} /> 模型调用观测</h2>
                  <p className="muted">{llmUsage.data?.scope || "当前进程启动以来累计"}</p>
                </div>
              </div>
              {llmUsage.data ? (
                <>
                  <div className="metric-grid compact-metrics">
                    <div className="metric"><small>模型调用</small><strong>{llmUsage.data.usage.calls}</strong></div>
                    <div className="metric"><small>总 Token</small><strong>{llmUsage.data.usage.total_tokens}</strong></div>
                    <div className="metric"><small>平均 Token/次</small><strong>{llmUsage.data.avg_tokens_per_call}</strong></div>
                  </div>
                  <div className="list">
                    <div className="spend-row"><span>模型</span><b>{llmUsage.data.config.model}</b></div>
                    <div className="spend-row"><span>模式</span><b>thinking {llmUsage.data.config.thinking}</b></div>
                    <div className="spend-row"><span>最大输出</span><b>{llmUsage.data.config.max_tokens} tokens</b></div>
                    <div className="spend-row"><span>Prompt 版本</span><b>{llmUsage.data.prompt_version}</b></div>
                  </div>
                </>
              ) : (
                <p className="muted">暂无模型调用数据。</p>
              )}
            </section>
          </div>

          <section className="panel agent-activity">
            <div className="section-head">
              <div>
                <h2>Agent 动态</h2>
                <p className="muted">最近的自动判断、工具调用和审计记录。</p>
              </div>
              <Bot size={22} aria-hidden="true" />
            </div>
            <div className="list">
              {recentAudit.isLoading && <Skeleton rows={3} />}
              {(recentAudit.data || []).map((event) => (
                <div className="row activity-row" key={event.id}>
                  <span className="row-main">
                    <strong>{event.agent_sentence}</strong>
                    <small>{event.created_at} · {event.event_type}</small>
                  </span>
                </div>
              ))}
              {!recentAudit.isLoading && !recentAudit.data?.length && <EmptyState title="暂无 Agent 动态" />}
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
