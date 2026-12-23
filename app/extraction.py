from __future__ import annotations

import json
import re
from typing import Any

from .schemas import normalize_fields, parse_number


def parse_llm_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response must be a JSON object")
    return parsed


def _search(pattern: str, text: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _search_money(patterns: list[str], text: str) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return parse_number(match.group(1))
    return None


def _normalize_date(text: str) -> str:
    raw = text.strip()
    if not raw:
        return ""
    match = re.search(r"(\d{4})[年/\-.](\d{1,2})[月/\-.](\d{1,2})", raw)
    if not match:
        return raw
    year, month, day = match.groups()
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def _infer_category(text: str) -> str:
    rules = [
        (("餐饮", "咖啡", "饭店", "餐厅", "外卖"), "餐饮"),
        (("出租", "地铁", "高铁", "航空", "车票", "交通"), "交通出行"),
        (("云服务", "服务器", "软件", "办公", "打印", "耗材"), "办公/云服务"),
        (("酒店", "住宿", "宾馆"), "差旅住宿"),
    ]
    for keywords, category in rules:
        if any(keyword in text for keyword in keywords):
            return category
    return "其他"


def _looks_like_item_name(line: str) -> bool:
    text = line.strip()
    if not text:
        return False
    if re.search(r"[￥¥]\s*\d", text):
        return False
    if re.fullmatch(r"[0-9\s./年月日套个张份件次\-]+", text):
        return False
    if re.search(r"(规格|数量|金额|税额|单价|合计|价税|项目名称|商品名称|明细)", text):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z]", text))


def _extract_line_item_name(text: str) -> str:
    colon_value = _search(r"(?:项目名称|商品名称|明细)\s*[：:]\s*([^\n]+)", text)
    if colon_value:
        return colon_value

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        if re.fullmatch(r"(?:项目名称|商品名称|明细)", line):
            for candidate in lines[index + 1 : index + 8]:
                if _looks_like_item_name(candidate):
                    return candidate
    for index, line in enumerate(lines):
        if re.search(r"(?:项目名称|商品名称|明细).*(?:规格|数量|金额|单价)", line):
            for candidate in lines[index + 1 : index + 6]:
                if re.search(r"(?:规格|数量|金额|单价|凭证编号|备注)", candidate):
                    continue
                name = re.sub(r"[￥¥]\s*\d.*$", "", candidate).strip()
                name = re.sub(
                    r"\s+\d+(?:\.\d+)?\s*(?:套|个|张|份|件|次|晚|天|间夜|人|项|批|趟)?(?:\s*/\s*\S+)?$",
                    "",
                    name,
                ).strip()
                if name and _looks_like_item_name(name):
                    return name
    return ""


def fallback_extract_fields(text: str) -> dict[str, Any]:
    compact = text.replace("\r", "\n")
    invoice_code = _search(r"发票代码\s*[：:]\s*([A-Z0-9\-]+)", compact)
    invoice_number = _search(r"发票号码\s*[：:]\s*([A-Z0-9\-]+)", compact)
    issue_date = _normalize_date(
        _search(r"(?:开票日期|日期|消费日期)\s*[：:]\s*([0-9年月/\-.]+)", compact)
    )
    seller_name = _search(
        r"(?:销售方名称|销售方|商户名称|商户|店名)\s*[：:]\s*([^\n]+)", compact
    )
    buyer_name = _search(r"(?:购买方名称|购买方)\s*[：:]\s*([^\n]+)", compact)
    buyer_tax_id = _search(r"(?:纳税人识别号|税号)\s*[：:]\s*([A-Z0-9]+)", compact)
    currency = _search(r"(?:币种|货币)\s*[：:]\s*([A-Za-z\u4e00-\u9fff¥￥]+)", compact) or "CNY"
    item_name = _extract_line_item_name(compact)

    total = _search_money(
        [
            r"(?:价税合计|合计金额|总金额|应付|实付|合计)\s*(?:[：:])?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]{1,2})?)",
        ],
        compact,
    )
    tax = _search_money(
        [r"税额\s*(?:[：:])?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]{1,2})?)"],
        compact,
    )
    subtotal = _search_money(
        [
            r"(?<!合计)金额\s*(?:[：:])?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]{1,2})?)",
            r"小计\s*(?:[：:])?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]{1,2})?)",
        ],
        compact,
    )
    if subtotal is None and total is not None and tax is not None:
        subtotal = round(total - tax, 2)
    if total is None and subtotal is not None and tax is not None:
        total = round(subtotal + tax, 2)

    document_type = "小票" if any(word in compact for word in ("小票", "收据", "POS")) else "发票"
    fields = normalize_fields(
        {
            "document_type": document_type,
            "seller_name": seller_name,
            "invoice_code": invoice_code,
            "invoice_number": invoice_number,
            "issue_date": issue_date,
            "buyer_name": buyer_name,
            "buyer_tax_id": buyer_tax_id,
            "subtotal_amount": subtotal,
            "tax_amount": tax,
            "total_amount": total,
            "category": _search(r"(?:消费类别|费用类别)\s*[：:]\s*([^\n]+)", compact)
            or _infer_category(compact),
            "currency": currency.upper(),
            "payment_method": _search(r"(?:支付方式|付款方式)\s*[：:]\s*([^\n]+)", compact),
            "line_items": [{"name": item_name, "amount": total}] if item_name else [],
        }
    )

    filled = sum(1 for key, value in fields.items() if key not in {"notes", "line_items", "currency"} and value)
    if fields["line_items"]:
        filled += 1
    fields["confidence"] = min(0.9, round(0.25 + filled / 18, 2))
    if not invoice_number and document_type == "发票":
        fields["notes"].append("规则抽取未找到发票号码")
    return fields
