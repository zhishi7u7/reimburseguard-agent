"""Render eval/report.json and reference_report.json into a standalone HTML report."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def main() -> None:
    report = json.loads((ROOT / "eval" / "report.json").read_text(encoding="utf-8"))
    reference = json.loads((ROOT / "eval" / "reference_report.json").read_text(encoding="utf-8"))
    improved = report["metrics"]
    ref = reference["metrics"]
    comparison = [
        ("端到端一次通过率", pct(ref["e2e_pass_rate"]), pct(improved["e2e_pass_rate"]), "决策 + 字段 + 改值留痕"),
        ("违规拦截召回率", pct(ref["violation_interception_recall"]), pct(improved["violation_interception_recall"]), "预期拦截用例实际拦截"),
        ("风险转人工召回率", pct(ref["risk_review_recall"]), pct(improved["risk_review_recall"]), "预期拦截/复核用例均未直接放行"),
        ("字段抽取准确率", pct(ref["field_extraction_accuracy"]), pct(improved["field_extraction_accuracy"]), "逐字段微平均"),
        ("误报率", pct(ref["false_positive_rate"]), pct(improved["false_positive_rate"]), "合规票据被误拦/误转人工"),
        ("平均耗时", f"{ref['avg_latency_ms']:.1f} ms", f"{improved['avg_latency_ms']:.1f} ms", "单用例完整链路"),
        ("平均人工介入", f"{ref['avg_human_interventions']:.2f} 次", f"{improved['avg_human_interventions']:.2f} 次", "放行/复核确认次数"),
        ("Token 成本", f"¥{ref['token_cost']:.4f}", f"¥{improved['token_cost']:.4f}", "rule 模式离线；llm 实测见 README"),
    ]
    rows = "\n".join(
        f"<tr><td>{name}</td><td class='before'>{before}</td><td class='after'>{after}</td><td class='note'>{note}</td></tr>"
        for name, before, after, note in comparison
    )
    categories = []
    for category, item in improved["categories"].items():
        rate = round(item["e2e_passed"] / item["total"] * 100) if item["total"] else 0
        categories.append(
            f"<div class='category-row'><span>{category}</span><div class='bar'><i style='width:{rate}%'></i></div>"
            f"<b>{item['e2e_passed']}/{item['total']}</b></div>"
        )
    cases_rows = []
    for item in report["cases"]:
        badge = "pass" if item["e2e_success"] else "fail"
        hit = "、".join(item["actual_hit_keys"][:3]) + ("…" if len(item["actual_hit_keys"]) > 3 else "")
        cases_rows.append(
            f"<tr><td>{item['id']}</td><td>{item['category']}</td><td>{item['expected_decision']}</td>"
            f"<td>{item['actual_decision']}</td><td><span class='badge {badge}'>{'PASS' if item['e2e_success'] else 'FAIL'}</span></td>"
            f"<td>{item['fields_correct']}/{item['fields_total']}</td><td class='mono'>{hit or '—'}</td></tr>"
        )
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>ReimburseGuard 评测报告</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #f3f2ed; color: #202929; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; }}
  .page {{ width: 1440px; min-height: 1080px; padding: 46px 56px 48px; background: radial-gradient(900px 280px at 78% 0%, rgba(228,239,235,.6), transparent 70%), linear-gradient(180deg, #f8faf8 0%, #f3f2ed 100%); }}
  .top {{ display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 30px; }}
  .eyebrow {{ color: #557b79; text-transform: uppercase; letter-spacing: .025em; font-weight: 600; font-size: 12px; margin: 0 0 8px; }}
  h1 {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; font-weight: 500; font-size: 40px; margin: 0 0 8px; letter-spacing: -.035em; line-height: 1.12; }}
  .sub {{ color: #5f6d6b; margin: 0; font-size: 14px; }}
  .stamp {{ background: #25414a; color: #fff; padding: 10px 16px; border-radius: 999px; font-weight: 500; font-size: 13px; box-shadow: 0 8px 20px rgba(19,37,41,.16); }}
  .cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 22px; }}
  .card {{ background: #fcfcfa; border: 1px solid rgba(32,41,41,.09); border-radius: 24px; padding: 22px 24px; box-shadow: 0 10px 28px rgba(19,37,41,.055); }}
  .card small {{ color: #5f6d6b; font-weight: 500; font-size: 12px; }}
  .card strong {{ display: block; margin: 8px 0 4px; font-size: 34px; line-height: 1; color: #25414a; font-weight: 500; letter-spacing: -.035em; }}
  .card span {{ font-size: 12px; color: #7c8986; }}
  .card.warn strong {{ color: #9b4338; }}
  .grid {{ display: grid; grid-template-columns: 1.32fr .86fr; gap: 18px; }}
  .panel {{ background: #fcfcfa; border: 1px solid rgba(32,41,41,.09); border-radius: 24px; padding: 24px; box-shadow: 0 10px 28px rgba(19,37,41,.055); }}
  .panel h2 {{ margin: 0 0 4px; font-size: 18px; }}
  .panel p.desc {{ margin: 0 0 14px; color: #5f6d6b; font-size: 12px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th {{ text-align: left; padding: 9px 10px; font-size: 11px; color: #7c8986; text-transform: uppercase; letter-spacing: .06em; border-bottom: 1px solid rgba(32,41,41,.1); }}
  td {{ padding: 10px 10px; border-bottom: 1px solid rgba(32,41,41,.07); font-size: 13px; }}
  td.before {{ color: #7f6b58; font-weight: 500; }}
  td.after {{ color: #25414a; font-weight: 600; font-size: 15px; }}
  td.note {{ color: #5f6d6b; font-size: 12px; }}
  .category-row {{ display: grid; grid-template-columns: 104px 1fr 40px; gap: 10px; align-items: center; margin: 11px 0; font-size: 12px; }}
  .bar {{ height: 9px; background: #e4efeb; border-radius: 999px; overflow: hidden; }}
  .bar i {{ display: block; height: 100%; background: linear-gradient(90deg, #557b79, #25414a); border-radius: inherit; }}
  .category-row b {{ text-align: right; color: #25414a; }}
  .split {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 14px; }}
  .mini {{ border: 1px solid rgba(32,41,41,.09); border-radius: 16px; padding: 12px; background: #f4f8f6; }}
  .mini strong {{ display: block; font-size: 20px; color: #29251f; }}
  .mini small {{ color: #8b8275; font-size: 11px; }}
  .cases {{ margin-top: 18px; }}
  .cases td {{ padding: 7px 8px; font-size: 12px; }}
  .cases th {{ padding: 7px 8px; }}
  .badge {{ padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 900; }}
  .badge.pass {{ background: #e4efeb; color: #25414a; }}
  .badge.fail {{ background: #f6e3df; color: #9b4338; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: #6f675c; }}
  .foot {{ margin-top: 16px; color: #968d80; font-size: 11px; display: flex; justify-content: space-between; }}
</style></head>
<body><div class="page">
  <div class="top">
    <div><p class="eyebrow">ReimburseGuard · Offline Evaluation Harness</p>
      <h1>智票风控 Agent 评测报告</h1>
      <p class="sub">30 条合成用例 · rule 模式离线运行 · 对比传统硬编码方案 · 生成于 {report['generated_at'][:19].replace('T', ' ')}</p></div>
    <div class="stamp">真实运行数据 · 无编造指标</div>
  </div>
  <div class="cards">
    <div class="card"><small>端到端一次通过率</small><strong>{pct(improved['e2e_pass_rate'])}</strong><span>{improved['e2e_passed']}/{improved['total_cases']} 用例 · 传统方案 {pct(ref['e2e_pass_rate'])}</span></div>
    <div class="card"><small>违规拦截召回率</small><strong>{pct(improved['violation_interception_recall'])}</strong><span>{improved['violation_caught']}/{improved['violation_cases']} 违规 · 传统方案 {pct(ref['violation_interception_recall'])}</span></div>
    <div class="card warn"><small>误报率</small><strong>{pct(improved['false_positive_rate'])}</strong><span>{improved['false_positives']}/{improved['pass_cases']} 合规票据 · 传统方案 {pct(ref['false_positive_rate'])}</span></div>
    <div class="card"><small>字段抽取准确率</small><strong>{pct(improved['field_extraction_accuracy'])}</strong><span>{improved['field_correct']}/{improved['field_total']} 字段 · 传统方案 {pct(ref['field_extraction_accuracy'])}</span></div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>传统方案 vs ReimburseGuard</h2>
      <p class="desc">同一份 30 条合成数据集、同一套 OCR 与规则抽取，只替换政策/风控决策路径。</p>
      <table><thead><tr><th>指标</th><th>传统方案</th><th>ReimburseGuard</th><th>口径</th></tr></thead><tbody>{rows}</tbody></table>
      <div class="split">
        <div class="mini"><small>平均风险转人工召回</small><strong>{pct(improved['risk_review_recall'])}</strong><small>传统方案 {pct(ref['risk_review_recall'])}</small></div>
        <div class="mini"><small>Token 用量</small><strong>{improved['total_tokens']}</strong><small>rule 模式不调用大模型；llm 实测见 README</small></div>
      </div>
    </div>
    <div class="panel">
      <h2>分类通过率</h2>
      <p class="desc">正常 8 / 超限 5 / 重复 5 / 拆票 3 / 低置信度缺件 4 / 人工改值 3 / 政策例外 2</p>
      {''.join(categories)}
      <div class="mini" style="margin-top:18px"><small>平均耗时</small><strong>{improved['avg_latency_ms']:.1f} ms</strong><small>含 OCR、字段抽取、匹配、风控、政策与审计入库</small></div>
    </div>
  </div>
  <div class="panel cases">
    <h2>逐用例明细（前 12 条）</h2>
    <p class="desc">完整 30 条见 eval/report.md 与 eval/report.json。</p>
    <table><thead><tr><th>用例</th><th>类别</th><th>预期</th><th>实际</th><th>结论</th><th>字段</th><th>命中 rule_key</th></tr></thead>
    <tbody>{''.join(cases_rows[:12])}</tbody></table>
  </div>
  <div class="foot"><span>数据来源：eval/report.json · eval/reference_report.json</span><span>ReimburseGuard 智票风控 Agent</span></div>
</div></body></html>"""
    output = ROOT / "docs" / "eval_report.html"
    output.write_text(html, encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
