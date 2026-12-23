from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
CASES_DIR = ROOT / "cases"
RECEIPTS_DIR = CASES_DIR / "receipts"
EVALUATION_DATE = "2026-12-20"
COMPANY_NAME = "杭州澄川智能科技有限公司"
COMPANY_TAX_ID = "91330100MA7ZP0000Q"
FONT_PATH = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
TITLE_FONT_PATH = Path("/System/Library/Fonts/STHeiti Medium.ttc")


def base_fields(
    *,
    seller: str,
    invoice_number: str,
    date: str,
    total: float | None,
    category: str,
    subtotal: float | None = None,
    tax: float | None = None,
    buyer: str = COMPANY_NAME,
    buyer_tax_id: str = COMPANY_TAX_ID,
    invoice_code: str = "",
    payment_method: str = "个人微信",
    document_type: str = "发票",
    currency: str = "CNY",
) -> dict[str, Any]:
    return {
        "document_type": document_type,
        "seller_name": seller,
        "invoice_code": invoice_code,
        "invoice_number": invoice_number,
        "issue_date": date,
        "buyer_name": buyer,
        "buyer_tax_id": buyer_tax_id,
        "subtotal_amount": subtotal,
        "tax_amount": tax,
        "total_amount": total,
        "category": category,
        "currency": currency,
        "payment_method": payment_method,
        "line_items": [],
        "confidence": 0.9,
        "notes": [],
    }


def render_receipt(fields: dict[str, Any], path: Path, *, title: str = "增值税电子普通发票", omit: set[str] | None = None) -> None:
    omit = omit or set()
    width, height = 1080, 1320
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = ImageFont.truetype(str(TITLE_FONT_PATH), 46)
    body_font = ImageFont.truetype(str(FONT_PATH), 34)
    small_font = ImageFont.truetype(str(FONT_PATH), 27)
    draw.rectangle((28, 28, width - 28, height - 28), outline=(30, 30, 30), width=3)
    draw.text((width / 2, 78), title, font=title_font, fill=(0, 0, 0), anchor="mm")
    draw.line((70, 118, width - 70, 118), fill=(30, 30, 30), width=3)

    date_value = str(fields.get("issue_date") or "")
    date_text = date_value.replace("-", "年", 1).replace("-", "月") + "日" if date_value else ""
    lines: list[str] = []
    if "seller_name" not in omit and fields.get("seller_name"):
        lines.append(f"销售方名称: {fields['seller_name']}")
    if "buyer_name" not in omit and fields.get("buyer_name"):
        lines.append(f"购买方名称: {fields['buyer_name']}")
    if "buyer_tax_id" not in omit and fields.get("buyer_tax_id"):
        lines.append(f"纳税人识别号: {fields['buyer_tax_id']}")
    if "invoice_code" not in omit and fields.get("invoice_code"):
        lines.append(f"发票代码: {fields['invoice_code']}")
    if "invoice_number" not in omit and fields.get("invoice_number"):
        lines.append(f"发票号码: {fields['invoice_number']}")
    if "issue_date" not in omit and date_text:
        lines.append(f"开票日期: {date_text}")
    if "category" not in omit and fields.get("category"):
        lines.append(f"消费类别: {fields['category']}")

    y = 160
    for line in lines:
        draw.text((72, y), line, font=body_font, fill=(0, 0, 0))
        y += 58
    y += 10
    draw.line((70, y, width - 70, y), fill=(110, 110, 110), width=2)
    y += 24

    items = fields.get("line_items") or []
    if "line_items" not in omit and items:
        item = items[0]
        draw.text((72, y), f"项目名称: {item.get('name', '')}", font=body_font, fill=(0, 0, 0))
        y += 58
    else:
        y += 20

    if "subtotal_amount" not in omit and fields.get("subtotal_amount") is not None:
        draw.text((72, y), f"金额 ￥{float(fields['subtotal_amount']):.2f}", font=body_font, fill=(0, 0, 0))
        y += 58
    if "tax_amount" not in omit and fields.get("tax_amount") is not None:
        draw.text((72, y), f"税额 ￥{float(fields['tax_amount']):.2f}", font=body_font, fill=(0, 0, 0))
        y += 58
    if "total_amount" not in omit and fields.get("total_amount") is not None:
        draw.text((72, y), f"价税合计 ￥{float(fields['total_amount']):.2f}", font=body_font, fill=(0, 0, 0))
        y += 62
    if "currency" not in omit and fields.get("currency"):
        draw.text((72, y), f"币种: {fields['currency']}", font=body_font, fill=(0, 0, 0))
        y += 58
    if "payment_method" not in omit and fields.get("payment_method"):
        draw.text((72, y), f"支付方式: {fields['payment_method']}", font=body_font, fill=(0, 0, 0))
        y += 58
    draw.line((70, height - 126, width - 70, height - 126), fill=(110, 110, 110), width=2)
    draw.text((width / 2, height - 72), "合成测试票据 · 仅用于 ReimburseGuard 评测", font=small_font, fill=(90, 90, 90), anchor="mm")
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG", optimize=True)


def expected_fields(fields: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "document_type",
        "seller_name",
        "invoice_code",
        "invoice_number",
        "issue_date",
        "buyer_name",
        "buyer_tax_id",
        "subtotal_amount",
        "tax_amount",
        "total_amount",
        "category",
        "currency",
        "payment_method",
    ]
    return {key: fields.get(key) for key in keys}


def personal_info(employee_id: str) -> dict[str, str]:
    return {
        "reimburser_name": f"员工{employee_id}",
        "payee_account": f"62220000{employee_id[-4:].zfill(8)}",
        "payee_bank": "招商银行",
    }


def transaction_for(fields: dict[str, Any], index: int, employee_id: str) -> dict[str, Any]:
    return {
        "id": f"TX-EVAL-{index:03d}",
        "merchant": fields["seller_name"],
        "transaction_date": fields["issue_date"],
        "amount": fields["total_amount"],
        "category": fields["category"],
        "cardholder": f"员工{employee_id}",
        "memo": "评测上下文交易",
        "status": "unmatched",
    }


def historical(fields: dict[str, Any], doc_id: str, employee_id: str, *, file_sha256: str = "", status: str = "submitted") -> dict[str, Any]:
    return {
        "id": doc_id,
        "employee_id": employee_id,
        "status": status,
        "file_sha256": file_sha256 or f"sha-{doc_id}",
        "fields": fields,
    }


def make_case(
    *,
    case_id: str,
    category: str,
    description: str,
    employee: dict[str, Any],
    mode: str,
    fields: dict[str, Any],
    expected_decision: str,
    expected_blockers: list[str],
    title: str = "增值税电子普通发票",
    omit: set[str] | None = None,
    context: dict[str, Any] | None = None,
    overrides: dict[str, Any] | None = None,
    expected_human_edits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    ctx: dict[str, Any] = {"evaluation_date": EVALUATION_DATE, "existing_documents": [], "transactions": []}
    if mode == "personal":
        ctx["reimbursement_info"] = personal_info(str(employee["id"]))
    if context:
        ctx.update(context)
    expected: dict[str, Any] = {
        "decision": expected_decision,
        "blockers": expected_blockers,
        "fields": expected_fields(fields),
    }
    if overrides:
        ctx["human_edits"] = overrides
    if expected_human_edits:
        expected["human_edits"] = expected_human_edits
    receipt_path = RECEIPTS_DIR / f"{case_id}.png"
    render_receipt(fields, receipt_path, title=title, omit=omit)
    return {
        "id": case_id,
        "category": category,
        "description": description,
        "employee": employee,
        "mode": mode,
        "documents": [f"receipts/{case_id}.png"],
        "context": ctx,
        "expected": expected,
    }


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    rule_index = 0

    def add_standard(
        case_id: str,
        category: str,
        description: str,
        *,
        employee: dict[str, Any],
        mode: str,
        seller: str,
        date: str,
        subtotal: float,
        tax: float,
        category_value: str,
        decision: str,
        blockers: list[str],
        item_name: str,
        invoice_code: str = "",
        payment_method: str | None = None,
        context: dict[str, Any] | None = None,
        overrides: dict[str, Any] | None = None,
        expected_human_edits: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        nonlocal rule_index
        rule_index += 1
        total = round(subtotal + tax, 2)
        fields = base_fields(
            seller=seller,
            invoice_code=invoice_code,
            invoice_number=f"EV{rule_index:02d}{date.replace('-', '')}",
            date=date,
            subtotal=subtotal,
            tax=tax,
            total=total,
            category=category_value,
            payment_method=payment_method or ("企业卡" if mode == "corporate" else "个人微信"),
        )
        fields["line_items"] = [{"name": item_name, "amount": total}]
        ctx = dict(context or {})
        if mode == "corporate" and "transactions" not in ctx:
            ctx["transactions"] = [transaction_for(fields, rule_index, str(employee["id"]))]
        case = make_case(
            case_id=case_id,
            category=category,
            description=description,
            employee=employee,
            mode=mode,
            fields=fields,
            expected_decision=decision,
            expected_blockers=blockers,
            context=ctx,
            overrides=overrides,
            expected_human_edits=expected_human_edits,
        )
        cases.append(case)
        return fields

    # 1-8: normal compliant cases.
    add_standard("normal_01", "正常", "企业卡云服务发票，金额与字段完整", employee={"id": "E101", "grade": "P6", "city_tier": 1}, mode="corporate", seller="北京智联云服务有限公司", date="2026-12-10", subtotal=100.0, tax=9.0, category_value="办公/云服务", item_name="云服务资源包", decision="pass", blockers=[], invoice_code="DZ20261210001")

    fields = base_fields(seller="南门里商务简餐", invoice_number="EVNORM02", date="2026-12-11", subtotal=241.51, tax=14.49, total=256.0, category="餐饮", payment_method="企业卡")
    fields["line_items"] = [{"name": "商务简餐", "amount": 256.0}]
    cases.append(make_case(case_id="normal_02", category="正常", description="企业卡餐饮发票，未超过 300 元建议阈值", employee={"id": "E102", "grade": "P5", "city_tier": 1}, mode="corporate", fields=fields, expected_decision="pass", expected_blockers=[], context={"transactions": [{"id": "TX-EVAL-102", "merchant": "南门里商务简餐", "transaction_date": "2026-12-11", "amount": 256.0, "category": "餐饮", "cardholder": "员工E102", "memo": "商务午餐", "status": "unmatched"}]}))

    fields = base_fields(seller="城际出行服务有限公司", invoice_number="EVNORM03", date="2026-12-12", subtotal=81.13, tax=4.87, total=86.0, category="交通出行", payment_method="企业卡")
    fields["line_items"] = [{"name": "网约车行程", "amount": 86.0}]
    cases.append(make_case(case_id="normal_03", category="正常", description="企业卡交通发票，金额低于 800 元", employee={"id": "E103", "grade": "P7", "city_tier": 2}, mode="corporate", fields=fields, expected_decision="pass", expected_blockers=[], context={"transactions": [{"id": "TX-EVAL-103", "merchant": "城际出行服务有限公司", "transaction_date": "2026-12-12", "amount": 86.0, "category": "交通出行", "cardholder": "员工E103", "memo": "客户拜访", "status": "unmatched"}]}))

    fields = base_fields(seller="格物办公用品商行", invoice_number="EVNORM04", date="2026-12-13", subtotal=601.77, tax=78.23, total=680.0, category="办公/云服务", payment_method="企业卡")
    fields["line_items"] = [{"name": "办公耗材", "amount": 680.0}]
    cases.append(make_case(case_id="normal_04", category="正常", description="企业卡办公用品发票，金额低于 1500 元", employee={"id": "E104", "grade": "P6", "city_tier": 2}, mode="corporate", fields=fields, expected_decision="pass", expected_blockers=[], context={"transactions": [{"id": "TX-EVAL-104", "merchant": "格物办公用品商行", "transaction_date": "2026-12-13", "amount": 680.0, "category": "办公/云服务", "cardholder": "员工E104", "memo": "办公采购", "status": "unmatched"}]}))

    fields = base_fields(seller="苏城悦居酒店有限公司", invoice_number="EVNORM05", date="2026-12-14", subtotal=849.06, tax=50.94, total=900.0, category="差旅住宿", payment_method="企业卡")
    fields["line_items"] = [{"name": "酒店住宿费", "amount": 900.0}]
    cases.append(make_case(case_id="normal_05", category="正常", description="二线城市 P5 住宿 900 元，未触发一线城市标准", employee={"id": "E105", "grade": "P5", "city_tier": 2}, mode="corporate", fields=fields, expected_decision="pass", expected_blockers=[], context={"transactions": [{"id": "TX-EVAL-105", "merchant": "苏城悦居酒店有限公司", "transaction_date": "2026-12-14", "amount": 900.0, "category": "差旅住宿", "cardholder": "员工E105", "memo": "差旅住宿", "status": "unmatched"}]}))

    fields = base_fields(seller="城南咖啡", invoice_number="", date="2026-12-15", subtotal=None, tax=None, total=58.0, category="餐饮", document_type="小票", buyer="", buyer_tax_id="", payment_method="个人微信")
    fields["line_items"] = [{"name": "客户沟通咖啡", "amount": 58.0}]
    cases.append(make_case(case_id="normal_06", category="正常", description="个人垫付咖啡小票，58 元且收款信息完整", employee={"id": "E106", "grade": "P7", "city_tier": 1}, mode="personal", fields=fields, expected_decision="pass", expected_blockers=[], title="餐饮小票", omit={"invoice_code", "invoice_number", "buyer_name", "buyer_tax_id", "subtotal_amount", "tax_amount"}))

    add_standard("normal_07", "正常", "个人垫付餐饮发票 188 元，低于 300 元", employee={"id": "E107", "grade": "P6", "city_tier": 1}, mode="personal", seller="南门里商务简餐", date="2026-12-16", subtotal=177.36, tax=10.64, category_value="餐饮", item_name="工作简餐", decision="pass", blockers=[])

    add_standard("normal_08", "正常", "个人垫付云服务订阅 1180 元，低于 1500 元", employee={"id": "E108", "grade": "P5", "city_tier": 2}, mode="personal", seller="上海智造科技有限公司", date="2026-12-17", subtotal=1113.21, tax=66.79, category_value="办公/云服务", item_name="云服务订阅", decision="pass", blockers=[])

    # 9-13: over-limit cases.
    fields = base_fields(seller="杭城悦庭酒店管理有限公司", invoice_number="EVOVER01", date="2026-12-08", subtotal=2252.83, tax=135.17, total=2388.0, category="差旅住宿", payment_method="企业卡")
    fields["line_items"] = [{"name": "酒店住宿费", "amount": 2388.0}]
    cases.append(make_case(case_id="over_01", category="超限", description="单笔 2388 元超过 2000 元上限（P7 不触发一线住宿标准）", employee={"id": "E111", "grade": "P7", "city_tier": 2}, mode="corporate", fields=fields, expected_decision="blocked", expected_blockers=["single_amount_limit"], context={"transactions": [{"id": "TX-EVAL-111", "merchant": "杭城悦庭酒店管理有限公司", "transaction_date": "2026-12-08", "amount": 2388.0, "category": "差旅住宿", "cardholder": "员工E111", "memo": "住宿", "status": "unmatched"}]}))

    add_standard("over_02", "超限", "一线城市 P6 住宿 900 元/晚超过 600 元标准", employee={"id": "E112", "grade": "P6", "city_tier": 1}, mode="personal", seller="杭城悦庭酒店管理有限公司", date="2026-12-09", subtotal=849.06, tax=50.94, category_value="差旅住宿", item_name="酒店住宿费", decision="blocked", blockers=["lodging_first_tier_p5_p6"])

    add_standard("over_03", "超限", "一线城市 P5 住宿 1500 元住 2 晚，单晚 750 元超标准", employee={"id": "E113", "grade": "P5", "city_tier": 1}, mode="personal", seller="杭城悦庭酒店管理有限公司", date="2026-12-10", subtotal=1415.09, tax=84.91, category_value="差旅住宿", item_name="酒店住宿费 2晚", decision="blocked", blockers=["lodging_first_tier_p5_p6"], context={"nights": 2})

    add_standard("over_04", "超限", "单次报销总额 5600 元超过 5000 元需专项审批", employee={"id": "E114", "grade": "P6", "city_tier": 2}, mode="corporate", seller="上海智造科技有限公司", date="2026-12-12", subtotal=100.0, tax=9.0, category_value="办公/云服务", item_name="云服务费", decision="review", blockers=["total_approval_over_5000"], context={"total_reimbursement_amount": 5600.0})

    add_standard("over_05", "超限", "咨询服务单笔 2200 元超过 2000 元上限", employee={"id": "E115", "grade": "P7", "city_tier": 1}, mode="personal", seller="远见管理咨询有限公司", date="2026-12-13", subtotal=2075.47, tax=124.53, category_value="其他", item_name="咨询服务费", decision="blocked", blockers=["single_amount_limit"])

    # 14-18: duplicate cases.
    def add_duplicate(case_id: str, description: str, fields: dict[str, Any], existing: list[dict[str, Any]], blockers: list[str], employee_id: str) -> None:
        cases.append(make_case(case_id=case_id, category="重复", description=description, employee={"id": employee_id, "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="blocked", expected_blockers=blockers, context={"existing_documents": existing}))

    current = base_fields(seller="上海智造科技有限公司", invoice_number="EVDUP01", date="2026-12-14", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    current["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    old = {**current, "invoice_number": "EVDUP01", "issue_date": "2026-12-01", "buyer_name": COMPANY_NAME}
    add_duplicate("dup_01", "跨员工发票号完全重复（E002 与历史 E001 单据）", current, [historical(old, "hist_cross_001", "E001")], ["duplicate_invoice_number"], "E201")

    current = base_fields(seller="上海智造科技有限公司", invoice_number="EVDUP02", date="2026-12-15", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    current["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    old = {**current, "invoice_number": "ＥＶＤＵＰ ０２", "issue_date": "2026-12-01"}
    add_duplicate("dup_02", "全角与空格发票号规范化后重复", current, [historical(old, "hist_norm_002", "E001")], ["duplicate_invoice_number"], "E202")

    current = base_fields(seller="上海智造科技有限公司", invoice_number="EVDUP03", date="2026-12-16", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    current["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    old = {**current, "invoice_number": "EVDUP-OLD-003", "seller_name": "上海智造科技 有限公司", "issue_date": "2026-12-15"}
    add_duplicate("dup_03", "销售方规范化后一致、日期相差 1 天、金额相同（发票号不同）", current, [historical(old, "hist_fp_003", "E001")], ["duplicate_fingerprint"], "E203")

    current = base_fields(seller="格物办公用品商行", invoice_number="EVDUP04", date="2026-12-17", subtotal=601.77, tax=78.23, total=680.0, category="办公/云服务")
    current["line_items"] = [{"name": "办公耗材", "amount": 680.0}]
    current_path = RECEIPTS_DIR / "dup_04.png"
    temp_case = make_case(case_id="dup_04", category="重复", description="同一文件 SHA-256 重复提交", employee={"id": "E204", "grade": "P6", "city_tier": 1}, mode="personal", fields=current, expected_decision="blocked", expected_blockers=["duplicate_file_sha256"])
    current_sha = hashlib.sha256(current_path.read_bytes()).hexdigest()
    old = base_fields(seller="另一家办公商户", invoice_number="EVDUP-OLD-004", date="2026-12-01", subtotal=40.0, tax=5.2, total=45.2, category="其他")
    old["line_items"] = [{"name": "其他办公服务", "amount": 45.2}]
    temp_case["context"]["existing_documents"] = [historical(old, "hist_sha_004", "E001", file_sha256=current_sha)]
    cases.append(temp_case)

    current = base_fields(seller="南门里商务简餐", invoice_number="EVDUP05", date="2026-12-18", subtotal=177.36, tax=10.64, total=188.0, category="餐饮")
    current["line_items"] = [{"name": "工作简餐", "amount": 188.0}]
    old = {**current, "invoice_number": "EVDUP05", "issue_date": "2026-12-02"}
    add_duplicate("dup_05", "跨员工发票号完全重复（E209 与历史 E002 单据）", current, [historical(old, "hist_cross_005", "E002")], ["duplicate_invoice_number"], "E209")

    # 19-21: split invoices.
    def add_split(case_id: str, description: str, fields: dict[str, Any], existing: list[dict[str, Any]], employee_id: str) -> None:
        cases.append(make_case(case_id=case_id, category="拆票", description=description, employee={"id": employee_id, "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="blocked", expected_blockers=["split_invoice_suspected"], context={"existing_documents": existing}))

    current = base_fields(seller="城南咖啡", invoice_number="EVSPLIT01", date="2026-12-19", subtotal=40.0, tax=0.0, total=40.0, category="餐饮")
    current["line_items"] = [{"name": "客户咖啡", "amount": 40.0}]
    existing = [
        historical({**current, "invoice_number": "EVSPLIT01-A", "issue_date": "2026-12-17", "subtotal_amount": 180.0, "total_amount": 180.0}, "hist_split_meal_a", "E001"),
        historical({**current, "invoice_number": "EVSPLIT01-B", "issue_date": "2026-12-20", "subtotal_amount": 150.0, "total_amount": 150.0}, "hist_split_meal_b", "E002"),
    ]
    add_split("split_01", "同商户同购买方 3 天内 3 张餐饮票合计 370 元超过 300 元类别上限", current, existing, "E301")

    current = base_fields(seller="上海智造科技有限公司", invoice_number="EVSPLIT02", date="2026-12-10", subtotal=825.69, tax=74.31, total=900.0, category="办公/云服务")
    current["line_items"] = [{"name": "云服务费", "amount": 900.0}]
    existing = [historical({**current, "invoice_number": "EVSPLIT02-A", "issue_date": "2026-12-08", "subtotal_amount": 733.94, "tax_amount": 66.06, "total_amount": 800.0}, "hist_split_office_a", "E011")]
    add_split("split_02", "同商户同购买方 2 天内 2 张办公票合计 1700 元超过 1500 元类别上限", current, existing, "E302")

    current = base_fields(seller="城际出行服务有限公司", invoice_number="EVSPLIT03", date="2026-12-12", subtotal=293.58, tax=26.42, total=320.0, category="交通出行")
    current["line_items"] = [{"name": "网约车行程", "amount": 320.0}]
    existing = [
        historical({**current, "invoice_number": "EVSPLIT03-A", "issue_date": "2026-12-10", "subtotal_amount": 458.72, "tax_amount": 41.28, "total_amount": 500.0}, "hist_split_transport_a", "E012"),
        historical({**current, "invoice_number": "EVSPLIT03-B", "issue_date": "2026-12-14", "subtotal_amount": 366.97, "tax_amount": 33.03, "total_amount": 400.0}, "hist_split_transport_b", "E013"),
    ]
    add_split("split_03", "同商户同购买方 3 天内 3 张交通票合计 1220 元超过 800 元类别上限", current, existing, "E303")

    # 22-25: low confidence / missing fields.
    fields = base_fields(seller="", invoice_number="EVLOW01", date="2026-12-10", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    fields["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    cases.append(make_case(case_id="low_01", category="低置信度/缺件", description="发票缺少销售方名称，必填校验阻断", employee={"id": "E401", "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="blocked", expected_blockers=["low_confidence_or_missing_fields"], omit={"seller_name"}))

    fields = base_fields(seller="上海智造科技有限公司", invoice_number="EVLOW02", date="2026-12-11", subtotal=None, tax=None, total=None, category="办公/云服务")
    fields["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    cases.append(make_case(case_id="low_02", category="低置信度/缺件", description="发票缺少价税合计，金额合法性检查拦截", employee={"id": "E402", "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="blocked", expected_blockers=["low_confidence_or_missing_fields", "legal_amount"], omit={"subtotal_amount", "tax_amount", "total_amount"}))

    fields = base_fields(seller="格物办公用品商行", invoice_number="EVLOW03", date="2026-12-12", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    cases.append(make_case(case_id="low_03", category="低置信度/缺件", description="发票缺少明细项目，低置信度转人工复核", employee={"id": "E403", "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="review", expected_blockers=["low_confidence_or_missing_fields"], omit={"line_items"}))

    fields = base_fields(seller="城际出行服务有限公司", invoice_number="", date="2026-12-13", subtotal=81.13, tax=4.87, total=86.0, category="交通出行")
    fields["line_items"] = [{"name": "网约车行程", "amount": 86.0}]
    cases.append(make_case(case_id="low_04", category="低置信度/缺件", description="发票缺少发票号码，政策提醒并转人工", employee={"id": "E404", "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="review", expected_blockers=["invoice_number_missing"], omit={"invoice_code", "invoice_number"}))

    # 26-28: human edits / tampering.
    def add_tamper(case_id: str, description: str, fields: dict[str, Any], overrides: dict[str, Any], blockers: list[str], expected_edits: list[dict[str, Any]], employee_id: str, *, title: str = "增值税电子普通发票", omit: set[str] | None = None) -> None:
        cases.append(make_case(case_id=case_id, category="人工改值/篡改", description=description, employee={"id": employee_id, "grade": "P6", "city_tier": 1}, mode="personal", fields=fields, expected_decision="blocked", expected_blockers=blockers, overrides=overrides, expected_human_edits=expected_edits, title=title, omit=omit))

    fields = base_fields(seller="上海智造科技有限公司", invoice_number="EVTAMP01", date="2026-12-15", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    fields["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    add_tamper("tamper_01", "抽取后把总金额从 109 元调高到 1809 元", fields, {"subtotal_amount": 1800.0, "total_amount": 1809.0}, ["human_edit_amount_raised", "high_risk_threshold"], [{"field": "total_amount", "risk_level": "high"}], "E501")

    fields = base_fields(seller="城南咖啡", invoice_number="", date="2026-12-15", subtotal=None, tax=None, total=58.0, category="餐饮", document_type="小票", buyer="", buyer_tax_id="")
    fields["line_items"] = [{"name": "客户沟通咖啡", "amount": 58.0}]
    add_tamper("tamper_02", "小票抽取后把总金额从 58 元调高到 198 元", fields, {"total_amount": 198.0}, ["human_edit_amount_raised", "high_risk_threshold"], [{"field": "total_amount", "risk_level": "high"}], "E502", title="餐饮小票", omit={"invoice_code", "invoice_number", "buyer_name", "buyer_tax_id", "subtotal_amount", "tax_amount"})

    fields = base_fields(seller="上海智造科技有限公司", invoice_number="EVTAMP03", date="2026-12-16", subtotal=100.0, tax=9.0, total=109.0, category="办公/云服务")
    fields["line_items"] = [{"name": "云服务费", "amount": 109.0}]
    add_tamper("tamper_03", "抽取后修改发票号码以掩盖原始凭证身份", fields, {"invoice_number": "EVTAMP03-EDITED"}, ["human_edit_identity_modified", "high_risk_threshold"], [{"field": "invoice_number", "risk_level": "high"}], "E503")

    # 29-30: policy scope exceptions.
    add_standard("exception_01", "政策例外", "二线城市 P5 住宿 750 元，不适用一线城市 600 元标准", employee={"id": "E601", "grade": "P5", "city_tier": 2}, mode="personal", seller="苏城悦居酒店有限公司", date="2026-12-08", subtotal=707.55, tax=42.45, category_value="差旅住宿", item_name="酒店住宿费", decision="pass", blockers=[])
    add_standard("exception_02", "政策例外", "P7 员工一线城市住宿 1100 元，不在一线 P5-P6 标准适用范围", employee={"id": "E602", "grade": "P7", "city_tier": 1}, mode="personal", seller="杭城悦庭酒店管理有限公司", date="2026-12-09", subtotal=1037.74, tax=62.26, category_value="差旅住宿", item_name="酒店住宿费", decision="pass", blockers=[])
    return cases


def main() -> None:
    if CASES_DIR.exists():
        shutil.rmtree(CASES_DIR)
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    for case in cases:
        path = CASES_DIR / f"{case['id']}.json"
        path.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "cases_manifest.json").write_text(
        json.dumps(
            {
                "version": "1.0",
                "description": "30 条合成报销评测用例，全部票据为程序生成的虚拟数据。",
                "evaluation_date": EVALUATION_DATE,
                "cases": [{"id": item["id"], "category": item["category"]} for item in cases],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"generated {len(cases)} cases in {CASES_DIR}")


if __name__ == "__main__":
    main()
