import {useState} from "react";
import {useMutation} from "@tanstack/react-query";
import {CheckCircle2, ClipboardCheck, FlaskConical} from "lucide-react";
import {api} from "../lib/apiClient";
import {humanizeError} from "../lib/humanizeError";
import type {PrecheckResult} from "../types";
import {Button} from "../components/Button";
import {GlassSelect} from "../components/GlassSelect";
import {StatusBadge} from "../components/StatusBadge";
import {useToast} from "../components/ToastProvider";

const CATEGORIES = ["餐饮", "交通出行", "差旅住宿", "办公/云服务", "其他"];
const CURRENCIES = ["CNY", "USD", "EUR", "HKD", "JPY"];

export function Precheck() {
  const toast = useToast();
  const [form, setForm] = useState({
    seller_name: "北京智联云服务有限公司",
    invoice_number: "PRECHECK20261224",
    issue_date: "2026-12-20",
    total_amount: "109",
    category: "办公/云服务",
    currency: "CNY",
    buyer_name: "杭州澄川智能科技有限公司",
    buyer_tax_id: "91330100MA7ZP0000Q",
    payment_method: "企业卡",
    employee_id: "E101",
    employee_grade: "P6",
    city_tier: "1",
    department: "研发部",
    cost_center: "CC-RD",
    project_code: "PRJ-AI",
    evaluation_date: "2026-12-20"
  });
  const [result, setResult] = useState<PrecheckResult | null>(null);
  const mutation = useMutation({
    mutationFn: () =>
      api.precheck({
        fields: {
          document_type: "发票",
          seller_name: form.seller_name,
          invoice_number: form.invoice_number,
          issue_date: form.issue_date,
          subtotal_amount: form.total_amount ? Number(form.total_amount) : null,
          tax_amount: 0,
          total_amount: form.total_amount ? Number(form.total_amount) : null,
          category: form.category,
          currency: form.currency,
          buyer_name: form.buyer_name,
          buyer_tax_id: form.buyer_tax_id,
          payment_method: form.payment_method,
          line_items: [{name: form.category, amount: form.total_amount ? Number(form.total_amount) : null}],
          confidence: 0.95
        },
        context: {
          employee_id: form.employee_id,
          employee_grade: form.employee_grade,
          city_tier: form.city_tier ? Number(form.city_tier) : null,
          department: form.department,
          cost_center: form.cost_center,
          project_code: form.project_code,
          evaluation_date: form.evaluation_date
        }
      }),
    onSuccess: (data) => {
      setResult(data);
      toast.success(`预检完成：${data.status}`);
    },
    onError: (error) => {
      const friendly = humanizeError(error);
      toast.error(friendly.message, friendly.technicalDetail);
    }
  });
  const set = (key: keyof typeof form, value: string) => setForm((current) => ({...current, [key]: value}));
  const triggered = result?.risk_result?.triggered_checks || result?.risk_result?.checks?.filter((item) => item.status === "triggered") || [];
  const matched = result?.policy_result.matched_rules || [];
  return (
    <main className="workspace precheck-page">
      <section className="panel policy-hero">
        <div className="section-head">
          <div>
            <p className="eyebrow">Employee Self-Check</p>
            <h1>报销前预检</h1>
            <p className="lead">员工在正式提交前先跑一遍字段完整性、风险、政策与外币折算检查，提前发现缺件、重复、超标准与预算问题。</p>
          </div>
          <Button
            variant="primary"
            icon={<ClipboardCheck size={16} />}
            loading={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            开始预检
          </Button>
        </div>
      </section>

      <div className="precheck-layout">
        <section className="panel" aria-label="预检表单">
          <h2><FlaskConical size={18} /> 票据与报销上下文</h2>
          <div className="precheck-form">
            <label className="field"><span>销售方 / 商户</span><input value={form.seller_name} onChange={(e) => set("seller_name", e.target.value)} /></label>
            <label className="field"><span>发票号码</span><input value={form.invoice_number} onChange={(e) => set("invoice_number", e.target.value)} /></label>
            <label className="field"><span>开票日期</span><input value={form.issue_date} onChange={(e) => set("issue_date", e.target.value)} placeholder="YYYY-MM-DD" /></label>
            <label className="field"><span>价税合计</span><input value={form.total_amount} onChange={(e) => set("total_amount", e.target.value)} /></label>
            <label className="field"><span>消费类别</span>
              <GlassSelect
                ariaLabel="消费类别"
                value={form.category}
                onChange={(value) => set("category", value)}
                options={CATEGORIES.map((item) => ({value: item, label: item}))}
              />
            </label>
            <label className="field"><span>币种</span>
              <GlassSelect
                ariaLabel="币种"
                value={form.currency}
                onChange={(value) => set("currency", value)}
                options={CURRENCIES.map((item) => ({value: item, label: item}))}
              />
            </label>
            <label className="field"><span>购买方名称</span><input value={form.buyer_name} onChange={(e) => set("buyer_name", e.target.value)} /></label>
            <label className="field"><span>购买方税号</span><input value={form.buyer_tax_id} onChange={(e) => set("buyer_tax_id", e.target.value)} /></label>
            <label className="field"><span>支付方式</span><input value={form.payment_method} onChange={(e) => set("payment_method", e.target.value)} /></label>
            <label className="field"><span>评估日期</span><input value={form.evaluation_date} onChange={(e) => set("evaluation_date", e.target.value)} /></label>
            <label className="field"><span>员工编号</span><input value={form.employee_id} onChange={(e) => set("employee_id", e.target.value)} /></label>
            <label className="field"><span>职级</span><input value={form.employee_grade} onChange={(e) => set("employee_grade", e.target.value)} /></label>
            <label className="field"><span>城市等级</span><input value={form.city_tier} onChange={(e) => set("city_tier", e.target.value)} /></label>
            <label className="field"><span>部门</span><input value={form.department} onChange={(e) => set("department", e.target.value)} /></label>
            <label className="field"><span>成本中心</span><input value={form.cost_center} onChange={(e) => set("cost_center", e.target.value)} /></label>
            <label className="field"><span>项目编号</span><input value={form.project_code} onChange={(e) => set("project_code", e.target.value)} /></label>
          </div>
          <p className="muted">预检不创建票据、不写数据库、不生成审计记录。</p>
        </section>

        <section className="panel precheck-result" aria-live="polite">
          <h2>预检结果</h2>
          {!result ? (
            <div className="sim-placeholder">
              <ClipboardCheck size={28} />
              <strong>等待预检</strong>
              <p className="muted">填写左侧信息并点击「开始预检」，系统会返回字段校验、风险检查项、命中政策条款与改进建议。</p>
            </div>
          ) : (
            <>
              <div className="sim-result-head">
                <div><small>预检日期 {result.checked_at}</small><h3>{result.status === "pass" ? "预检通过" : result.status === "blocked" ? "预检拦截" : "需要复核"}</h3></div>
                <StatusBadge value={result.status} />
              </div>
              <div className="sim-metrics">
                <span className="pill">风险分 {result.risk_score ?? 0}/100</span>
                <span className="pill danger">错误 {result.validation.errors.length}</span>
                <span className="pill warn">提醒 {result.validation.warnings.length}</span>
                <span className="pill">命中规则 {matched.length}</span>
              </div>
              {result.fx_conversion && result.fx_conversion.original_currency !== result.fx_conversion.base_currency && (
                <p className="sim-warn">
                  外币折算：{String(result.fx_conversion.original_amount)} {String(result.fx_conversion.original_currency)}
                  {" × "}{String(result.fx_conversion.exchange_rate)} = {String(result.fx_conversion.base_amount)} {String(result.fx_conversion.base_currency)}
                </p>
              )}
              <div className="precheck-suggestions">
                <h3>检查建议</h3>
                {result.suggestions.map((item) => <p key={item} className={result.status === "pass" ? "sim-pass" : "sim-warn"}>{item}</p>)}
              </div>
              {triggered.length > 0 && (
                <div className="precheck-section">
                  <h3>命中风险检查项</h3>
                  {triggered.map((check) => (
                    <article className="risk-check" key={check.key}>
                      <div className="risk-check-head"><strong>{check.title}</strong><span className="pill">{check.key}</span></div>
                      <p>{check.message}</p>
                    </article>
                  ))}
                </div>
              )}
              {matched.length > 0 && (
                <div className="precheck-section">
                  <h3>命中政策规则</h3>
                  {matched.map((rule) => (
                    <article className={`sim-rule sim-rule-${rule.effect}`} key={`${rule.rule_id}-${rule.rule_key}`}>
                      <strong>{rule.rule_key}</strong> <span className="pill">{rule.effect}</span>
                      <p>{rule.detail}</p><blockquote>{rule.clause_ref}</blockquote>
                    </article>
                  ))}
                </div>
              )}
              {result.status === "pass" && <p className="sim-pass"><CheckCircle2 size={15} /> 未命中拦截与提醒</p>}
            </>
          )}
        </section>
      </div>
    </main>
  );
}
