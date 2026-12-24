import {useMemo, useState} from "react";
import {Link} from "react-router-dom";
import {useQuery} from "@tanstack/react-query";
import {Download, FileSearch, Filter, RefreshCw} from "lucide-react";
import {api} from "../lib/apiClient";
import {Button} from "../components/Button";
import {EmptyState} from "../components/EmptyState";
import {GlassSelect} from "../components/GlassSelect";

const EVENT_OPTIONS: Array<[string, string]> = [
  ["", "全部事件"],
  ["policy_checked", "政策校验"],
  ["policy_exception_explained", "政策例外说明"],
  ["policy_escalated_for_review", "转交审批"],
  ["review_workflow_action", "复核协同"],
  ["appeal_submitted", "员工申诉"],
  ["appeal_resolved", "申诉处理"],
  ["invoice_verified", "发票查验"],
  ["human_fields_edited", "人工改字段"],
  ["human_review_requested", "转人工复核"],
  ["agent_confirmation_recorded", "人工确认提交"],
  ["automation_submitted", "提交完成"]
];

function eventLabel(value: string) {
  return EVENT_OPTIONS.find(([key]) => key === value)?.[1] || value;
}

export function AuditCenter() {
  const [q, setQ] = useState("");
  const [eventType, setEventType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [actor, setActor] = useState("");
  const params = useMemo(
    () => ({q, event_type: eventType, date_from: dateFrom, date_to: dateTo, actor, limit: "300"}),
    [q, eventType, dateFrom, dateTo, actor]
  );
  const eventsQuery = useQuery({
    queryKey: ["audit-events", params],
    queryFn: () => api.auditEvents(params)
  });
  const items = eventsQuery.data?.items || [];
  const reset = () => {
    setQ("");
    setEventType("");
    setDateFrom("");
    setDateTo("");
    setActor("");
  };
  return (
    <main className="workspace audit-center">
      <section className="panel policy-hero">
        <div className="section-head">
          <div>
            <p className="eyebrow">Audit Trail</p>
            <h1>审计日志检索</h1>
            <p className="lead">按关键词、事件类型、日期、操作人检索全量留痕；支持导出 CSV 用于内控复核。</p>
          </div>
          <div className="actions">
            <Button variant="ghost" icon={<RefreshCw size={15} />} onClick={() => eventsQuery.refetch()}>刷新</Button>
            <a className="btn btn-secondary" href={api.exportAuditUrl(params)} download>
              <Download size={15} /> 导出 CSV
            </a>
          </div>
        </div>
      </section>

      <section className="panel audit-filters" aria-label="审计筛选条件">
        <div className="audit-filter-grid">
          <label className="field">
            <span>关键词</span>
            <input value={q} onChange={(event) => setQ(event.target.value)} placeholder="票据号 / 文件名 / 原因 / 操作人" />
          </label>
          <label className="field">
            <span>事件类型</span>
            <GlassSelect
              ariaLabel="事件类型"
              value={eventType}
              onChange={setEventType}
              options={EVENT_OPTIONS.map(([value, label]) => ({value, label}))}
            />
          </label>
          <label className="field">
            <span>开始日期</span>
            <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} />
          </label>
          <label className="field">
            <span>结束日期</span>
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} />
          </label>
          <label className="field">
            <span>操作人</span>
            <input value={actor} onChange={(event) => setActor(event.target.value)} placeholder="财务复核 / 员工姓名" />
          </label>
          <div className="audit-filter-actions">
            <Button variant="ghost" icon={<Filter size={15} />} onClick={reset}>清空条件</Button>
          </div>
        </div>
      </section>

      <section className="panel" aria-label="审计事件列表">
        <div className="section-head">
          <div>
            <h2><FileSearch size={18} /> 事件明细</h2>
            <p className="muted">共匹配 {eventsQuery.data?.total ?? 0} 条，当前展示 {items.length} 条（最新在前）。</p>
          </div>
        </div>
        {eventsQuery.isLoading ? (
          <p className="muted">加载审计事件…</p>
        ) : items.length === 0 ? (
          <EmptyState title="没有匹配的审计事件" />
        ) : (
          <div className="audit-table-wrap">
            <table className="audit-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>票据</th>
                  <th>事件</th>
                  <th>标题</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {items.map((event) => (
                  <tr key={event.id}>
                    <td><small>{event.created_at.slice(0, 19).replace("T", " ")}</small></td>
                    <td>
                      {event.document_id ? (
                        <Link to={`/documents/${event.document_id}`}>{event.document_filename || event.document_id.slice(0, 8)}</Link>
                      ) : "—"}
                    </td>
                    <td><span className="pill">{eventLabel(event.event_type)}</span></td>
                    <td><strong>{event.title}</strong></td>
                    <td><code className="audit-detail-code">{JSON.stringify(event.detail).slice(0, 260)}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
