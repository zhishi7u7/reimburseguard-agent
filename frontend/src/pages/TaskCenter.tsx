import {useMemo, useState} from "react";
import {Link} from "react-router-dom";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Bot, Clock3, FileUp, Play, RefreshCw, RotateCcw, XCircle} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {BackgroundTask} from "../types";
import {Button} from "../components/Button";
import {EmptyState} from "../components/EmptyState";
import {StatusBadge} from "../components/StatusBadge";
import {useToast} from "../components/ToastProvider";

const ACTIVE_STATUSES = new Set(["queued", "running", "cancelling"]);

function taskTypeLabel(type: string) {
  if (type === "batch_upload") return "批量上传 OCR";
  if (type === "batch_agent") return "批量 Agent 处理";
  return type;
}

function taskProgress(task: BackgroundTask) {
  if (!task.total) return 0;
  return Math.round(((task.completed + task.failed) / task.total) * 100);
}

export function TaskCenter() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const tasksQuery = useQuery({
    queryKey: ["tasks"],
    queryFn: api.tasks,
    refetchInterval: (query) => {
      const data = query.state.data as BackgroundTask[] | undefined;
      return data?.some((task) => ACTIVE_STATUSES.has(task.status)) ? 2000 : 8000;
    }
  });
  const docsQuery = useQuery({queryKey: ["documents"], queryFn: api.documents});
  const tasks = tasksQuery.data || [];
  const docs = docsQuery.data || [];
  const candidateDocs = useMemo(
    () => docs.filter((doc) => doc.processing_stage !== "submitted").slice(0, 18),
    [docs]
  );

  const showError = (error: unknown) => {
    const friendly = humanizeError(error);
    toast.error(friendly.message, friendly.technicalDetail);
  };

  const refresh = () => {
    queryClient.invalidateQueries({queryKey: ["tasks"]});
    queryClient.invalidateQueries({queryKey: ["documents"]});
    queryClient.invalidateQueries({queryKey: ["dashboard"]});
    queryClient.invalidateQueries({queryKey: ["notifications"]});
  };

  const uploadMutation = useMutation({
    mutationFn: (selected: File[]) => api.createBatchUploadTask(selected),
    onSuccess: (task) => {
      setFiles([]);
      refresh();
      toast.success(`批量上传任务已创建：${task.total} 个文件，后台 OCR 处理中`);
    },
    onError: showError
  });

  const agentMutation = useMutation({
    mutationFn: (ids: string[]) => api.createBatchAgentTask(ids),
    onSuccess: (task) => {
      setSelectedDocs([]);
      refresh();
      toast.success(`批量 Agent 任务已创建：${task.total} 张票据`);
    },
    onError: showError
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelTask(id),
    onSuccess: () => {
      refresh();
      toast.info("已请求取消任务");
    },
    onError: showError
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => api.retryTask(id),
    onSuccess: () => {
      refresh();
      toast.info("失败项已重新入队");
    },
    onError: showError
  });

  const toggleDoc = (id: string) => {
    setSelectedDocs((items) => (items.includes(id) ? items.filter((item) => item !== id) : [...items, id]));
  };

  return (
    <main className="workspace task-center">
      <section className="panel policy-hero">
        <div className="section-head">
          <div>
            <p className="eyebrow">Async Task Center</p>
            <h1>异步任务中心</h1>
            <p className="lead">批量上传先做 OCR 入队，耗时的 LLM 字段理解与 Agent 处理进入后台队列；任务进度、失败项与重试均留痕。</p>
          </div>
          <Button variant="ghost" icon={<RefreshCw size={15} />} onClick={() => tasksQuery.refetch()}>刷新任务</Button>
        </div>
      </section>

      <div className="task-create-grid">
        <section className="panel" aria-label="批量上传任务">
          <div className="section-head">
            <div>
              <p className="eyebrow">Batch Upload</p>
              <h2><FileUp size={18} /> 批量上传票据</h2>
              <p className="muted">多选图片 / PDF / 文本小票，后台逐张执行 OCR，不阻塞页面。</p>
            </div>
          </div>
          <div className="task-upload-row">
            <label className="task-file-picker" htmlFor="task-files-input">
              <span className="task-file-picker-icon"><FileUp size={18} aria-hidden="true" /></span>
              <span className="task-file-picker-copy">
                <strong>{files.length ? `已选择 ${files.length} 个文件` : "选择票据文件"}</strong>
                <small>支持图片 / PDF / 文本小票，可一次多选</small>
              </span>
              <input
                id="task-files-input"
                aria-label="选择多张票据"
                className="visually-hidden"
                multiple
                type="file"
                accept=".png,.jpg,.jpeg,.pdf,.txt,.md,.csv"
                onChange={(event) => setFiles(Array.from(event.target.files || []))}
              />
            </label>
            <Button
              variant="primary"
              icon={<FileUp size={15} />}
              disabled={!files.length}
              loading={uploadMutation.isPending}
              onClick={() => uploadMutation.mutate(files)}
            >
              上传并创建任务{files.length ? `（${files.length}）` : ""}
            </Button>
          </div>
          {files.length > 0 && (
            <div className="task-file-list">
              {files.map((file) => (
                <span className="task-file-chip" key={`${file.name}-${file.size}`}>
                  <FileUp size={12} aria-hidden="true" /> {file.name}
                </span>
              ))}
            </div>
          )}
        </section>

        <section className="panel" aria-label="批量 Agent 任务">
          <div className="section-head">
            <div>
              <p className="eyebrow">Batch Agent</p>
              <h2><Bot size={18} /> 批量交给 Agent</h2>
              <p className="muted">勾选尚未提交的票据，后台逐张运行字段理解、政策校验与风险拦截。</p>
            </div>
            <Button
              variant="secondary"
              icon={<Play size={15} />}
              disabled={!selectedDocs.length}
              loading={agentMutation.isPending}
              onClick={() => agentMutation.mutate(selectedDocs)}
            >
              开始批量处理（{selectedDocs.length}）
            </Button>
          </div>
          <div className="task-doc-picker">
            {candidateDocs.map((doc) => (
              <label key={doc.id} className="task-doc-option">
                <input
                  type="checkbox"
                  checked={selectedDocs.includes(doc.id)}
                  onChange={() => toggleDoc(doc.id)}
                />
                <span>
                  <strong>{doc.filename}</strong>
                  <small>{doc.fields.seller_name || "待识别"} · {doc.processing_stage}</small>
                </span>
              </label>
            ))}
            {!candidateDocs.length && <p className="muted">暂无可处理的票据。</p>}
          </div>
        </section>
      </div>

      <section className="panel" aria-label="任务列表">
        <div className="section-head">
          <div>
            <p className="eyebrow">Task Queue</p>
            <h2>任务队列</h2>
            <p className="muted">共 {tasks.length} 个任务；运行中任务每 2 秒自动刷新。</p>
          </div>
        </div>
        {tasksQuery.isLoading ? (
          <p className="muted">加载任务中…</p>
        ) : tasks.length === 0 ? (
          <EmptyState title="暂无后台任务" />
        ) : (
          <div className="task-list">
            {tasks.map((task) => {
              const active = ACTIVE_STATUSES.has(task.status);
              return (
                <article className="task-card" key={task.id}>
                  <div className="task-card-head">
                    <div>
                      <strong>{taskTypeLabel(task.type)}</strong>
                      <small><Clock3 size={12} /> {task.created_at.slice(0, 19).replace("T", " ")} · ID {task.id.slice(0, 8)}</small>
                    </div>
                    <div className="actions">
                      <StatusBadge value={task.status} />
                      {active && (
                        <Button variant="ghost" icon={<XCircle size={14} />} loading={cancelMutation.isPending} onClick={() => cancelMutation.mutate(task.id)}>
                          取消
                        </Button>
                      )}
                      {task.failed > 0 && !active && (
                        <Button variant="ghost" icon={<RotateCcw size={14} />} loading={retryMutation.isPending} onClick={() => retryMutation.mutate(task.id)}>
                          重试失败项
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="task-progress" aria-label={`任务进度 ${taskProgress(task)}%`}>
                    <span style={{width: `${taskProgress(task)}%`}} />
                  </div>
                  <p className="muted task-stats">
                    进度 {taskProgress(task)}% · 完成 {task.completed} / {task.total} · 失败 {task.failed}
                    {task.error ? ` · ${task.error}` : ""}
                  </p>
                  <div className="task-items">
                    {task.items.map((item) => (
                      <div className={`task-item task-item-${item.status}`} key={item.id}>
                        <StatusBadge value={item.status} />
                        <span className="task-item-name">{item.name}</span>
                        {item.document_id ? <Link to={`/documents/${item.document_id}`}>打开工作台</Link> : null}
                        <small>{item.message}</small>
                      </div>
                    ))}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
