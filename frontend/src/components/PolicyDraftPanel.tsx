import {useRef, useState} from "react";
import {useMutation, useQueryClient} from "@tanstack/react-query";
import {FileText, Save, Sparkles, Upload} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {PolicyDraftResult, PolicyRecord} from "../types";
import {Button} from "./Button";
import {useToast} from "./ToastProvider";

export function PolicyDraftPanel() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<PolicyDraftResult | null>(null);
  const [draftText, setDraftText] = useState("");

  const parseMutation = useMutation({
    mutationFn: (selected: File) => api.policyDraftFromDocument(selected),
    onSuccess: (data) => {
      setResult(data);
      setDraftText(data.draft ? JSON.stringify(data.draft, null, 2) : "");
      if (data.draft) toast.success(`政策文档解析完成：${data.draft.rules?.length || 0} 条规则（${data.parser === "llm" ? "LLM" : "规则解析"}）`);
      else toast.info("未识别到可执行规则，可查看警告或手工新增");
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const saveMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.createPolicy(payload),
    onSuccess: (policy: PolicyRecord) => {
      queryClient.invalidateQueries({queryKey: ["policies"]});
      toast.success(`已保存草稿 v${policy.version}，请核对后手动激活`);
      setResult(null);
      setDraftText("");
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });

  const saveDraft = () => {
    let payload: Record<string, unknown>;
    try {
      payload = JSON.parse(draftText || "{}");
    } catch {
      toast.error("草稿 JSON 格式不正确");
      return;
    }
    if (!Array.isArray(payload.rules) || !payload.rules.length) {
      toast.error("草稿至少需要一条规则");
      return;
    }
    saveMutation.mutate({...payload, source_doc: file?.name || "policy-document"});
  };

  return (
    <section className="panel policy-draft-panel" aria-label="政策文档转草稿">
      <div className="section-head">
        <div>
          <p className="eyebrow">Document → Policy Draft</p>
          <h2>政策文档生成草稿</h2>
          <p className="muted">上传 md / txt / pdf / yaml 政策文档，由 LLM 或规则解析生成可执行规则草稿。仅保存为草稿，绝不会自动激活。</p>
        </div>
        <div className="actions">
          <input
            ref={inputRef}
            accept=".md,.txt,.pdf,.yaml,.yml,.json"
            aria-label="选择政策文档"
            className="visually-hidden"
            type="file"
            onChange={(event) => {
              const selected = event.target.files?.[0] || null;
              setFile(selected);
              setResult(null);
              setDraftText("");
            }}
          />
          <Button variant="secondary" icon={<FileText size={15} />} onClick={() => inputRef.current?.click()}>
            {file ? file.name : "选择政策文档"}
          </Button>
          <Button
            variant="primary"
            icon={<Sparkles size={15} />}
            disabled={!file}
            loading={parseMutation.isPending}
            onClick={() => file && parseMutation.mutate(file)}
          >
            解析为草稿
          </Button>
        </div>
      </div>

      {result && (
        <div className="policy-draft-result">
          <div className="sim-metrics">
            <span className="pill">{result.parser === "llm" ? "LLM 解析" : result.parser === "structured" ? "结构化文件" : "规则解析"}</span>
            <span className="pill">规则 {(result.draft?.rules || []).length} 条</span>
            <span className="pill">文本引擎 {result.text_engine || "—"}</span>
          </div>
          {result.warnings.length > 0 && (
            <div className="policy-draft-warnings">
              {result.warnings.map((warning) => <p className="sim-warn" key={warning}>{warning}</p>)}
            </div>
          )}
          {result.draft ? (
            <>
              <label className="field field-full">
                <span>草稿 JSON 预览（可人工修正名称、版本号、阈值与条款后保存）</span>
                <textarea rows={14} value={draftText} onChange={(event) => setDraftText(event.target.value)} />
              </label>
              <div className="dialog-actions">
                <Button variant="primary" icon={<Save size={15} />} loading={saveMutation.isPending} onClick={saveDraft}>
                  保存为政策草稿
                </Button>
              </div>
            </>
          ) : (
            <p className="muted">没有可保存的规则草稿，请检查文档内容或使用“新增规则”手工配置。</p>
          )}
        </div>
      )}
      {!result && !file && (
        <div className="policy-hint">
          <Upload size={16} />
          <span>可尝试上传一份制度文档，例如：“单笔报销超过 3000 元须拦截；餐饮超过 400 元提醒；风险分达到 80 分转人工复核。”</span>
        </div>
      )}
    </section>
  );
}
