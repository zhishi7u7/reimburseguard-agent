from __future__ import annotations

import json
import os
import urllib.request
import uuid
from datetime import datetime, date
from pathlib import Path
from typing import Any

import yaml

from .clock import business_today
from .schemas import normalize_fields, parse_number

ROOT = Path(__file__).resolve().parent.parent
EXCHANGE_RATES_PATH = ROOT / "config" / "exchange_rates.yaml"
SUPPLIERS_PATH = ROOT / "config" / "suppliers.yaml"
BUDGETS_PATH = ROOT / "config" / "budgets.yaml"
BASE_CURRENCIES = {"CNY", "RMB", "人民币", "¥", "￥", ""}


def _load_yaml(path: Path, env_name: str) -> dict[str, Any]:
    env_path = os.getenv(env_name, "").strip()
    target = Path(env_path) if env_path else path
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return raw if isinstance(raw, dict) else {}


def load_exchange_rates(path: Path | None = None) -> dict[str, Any]:
    raw = _load_yaml(path or EXCHANGE_RATES_PATH, "EXCHANGE_RATES_PATH")
    rates_raw = raw.get("rates") if isinstance(raw.get("rates"), dict) else {}
    rates: dict[str, float] = {}
    for key, value in rates_raw.items():
        try:
            rate = float(value)
        except (TypeError, ValueError):
            continue
        if rate > 0:
            rates[str(key).upper()] = rate
    base = str(raw.get("base_currency") or "CNY").upper()
    rates.setdefault(base, 1.0)
    return {
        "base_currency": base,
        "rates": rates,
        "as_of": str(raw.get("as_of") or business_today().isoformat()),
        "source": str(raw.get("source") or "manual-config"),
    }


def convert_amount(amount: Any, currency: Any, *, exchange_rates: dict[str, Any] | None = None) -> dict[str, Any]:
    config = exchange_rates or load_exchange_rates()
    base = str(config.get("base_currency") or "CNY").upper()
    rates = config.get("rates") or {}
    raw_currency = str(currency or "CNY").strip().upper()
    normalized = "CNY" if raw_currency in BASE_CURRENCIES else raw_currency
    value = parse_number(amount)
    rate = rates.get("CNY" if normalized == "CNY" else normalized)
    if rate is None and normalized in {"RMB", "人民币", "¥", "￥"}:
        rate = rates.get("CNY", 1.0)
    if value is None:
        return {
            "base_currency": base,
            "original_currency": normalized,
            "original_amount": None,
            "exchange_rate": rate,
            "base_amount": None,
            "rate_date": config.get("as_of"),
            "source": config.get("source"),
            "available": rate is not None,
        }
    if rate is None:
        return {
            "base_currency": base,
            "original_currency": normalized,
            "original_amount": value,
            "exchange_rate": None,
            "base_amount": None,
            "rate_date": config.get("as_of"),
            "source": config.get("source"),
            "available": False,
        }
    return {
        "base_currency": base,
        "original_currency": normalized,
        "original_amount": value,
        "exchange_rate": float(rate),
        "base_amount": round(value * float(rate), 2),
        "rate_date": config.get("as_of"),
        "source": config.get("source"),
        "available": True,
    }


def convert_fields_for_policy(
    fields: dict[str, Any],
    *,
    exchange_rates: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    data = normalize_fields(fields)
    conversion = convert_amount(data.get("total_amount"), data.get("currency"), exchange_rates=exchange_rates)
    if conversion["original_currency"] == conversion["base_currency"] or not conversion["available"]:
        return data, conversion
    rate = float(conversion["exchange_rate"])
    converted = dict(data)
    for key in ("subtotal_amount", "tax_amount", "total_amount"):
        value = parse_number(data.get(key))
        if value is not None:
            converted[key] = round(value * rate, 2)
    converted["currency"] = conversion["base_currency"]
    return normalize_fields(converted), conversion


def load_suppliers(path: Path | None = None) -> dict[str, Any]:
    raw = _load_yaml(path or SUPPLIERS_PATH, "SUPPLIERS_PATH")
    return {
        "blacklist": list(raw.get("blacklist") or []),
        "watchlist": list(raw.get("watchlist") or []),
        "whitelist": list(raw.get("whitelist") or []),
    }


def load_budgets(path: Path | None = None) -> dict[str, Any]:
    raw = _load_yaml(path or BUDGETS_PATH, "BUDGETS_PATH")
    return {
        "default_employee_limit": float(raw.get("default_employee_limit") or 0) or None,
        "employees": {str(k): float(v) for k, v in (raw.get("employees") or {}).items()},
        "departments": {str(k): float(v) for k, v in (raw.get("departments") or {}).items()},
        "cost_centers": {str(k): float(v) for k, v in (raw.get("cost_centers") or {}).items()},
        "projects": {str(k): float(v) for k, v in (raw.get("projects") or {}).items()},
    }


def determine_budget_scope(
    context: dict[str, Any],
    budgets: dict[str, Any],
) -> dict[str, Any] | None:
    """Pick the most specific configured budget scope for a document."""

    candidates = [
        ("project", str(context.get("project_code") or ""), (budgets.get("projects") or {})),
        ("cost_center", str(context.get("cost_center") or ""), (budgets.get("cost_centers") or {})),
        ("department", str(context.get("department") or ""), (budgets.get("departments") or {})),
        ("employee", str(context.get("employee_id") or ""), (budgets.get("employees") or {})),
    ]
    for kind, key, limits in candidates:
        if key and key in limits:
            return {"scope": kind, "key": key, "monthly_limit": float(limits[key])}
    if budgets.get("default_employee_limit"):
        return {"scope": "employee_default", "key": str(context.get("employee_id") or "default"), "monthly_limit": float(budgets["default_employee_limit"])}
    return None


def verify_invoice(fields: dict[str, Any], *, provider: str | None = None) -> dict[str, Any]:
    normalized = normalize_fields(fields)
    selected = (provider or os.getenv("INVOICE_VERIFY_PROVIDER", "mock") or "mock").lower()
    checked_at = datetime.now().isoformat(timespec="seconds")
    if selected == "http" and os.getenv("INVOICE_VERIFY_ENDPOINT", "").strip():
        endpoint = os.getenv("INVOICE_VERIFY_ENDPOINT", "").strip()
        token = os.getenv("INVOICE_VERIFY_TOKEN", "").strip()
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(
                {
                    "invoice_code": normalized.get("invoice_code"),
                    "invoice_number": normalized.get("invoice_number"),
                    "issue_date": normalized.get("issue_date"),
                    "total_amount": normalized.get("total_amount"),
                    "seller_name": normalized.get("seller_name"),
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8") or "{}")
            return {
                "provider": "http",
                "verification_id": str(payload.get("verification_id") or uuid.uuid4().hex[:12]),
                "status": str(payload.get("status") or "verified"),
                "valid": bool(payload.get("valid", True)),
                "message": str(payload.get("message") or "外部发票查验通过"),
                "checked_at": checked_at,
                "invoice_number": normalized.get("invoice_number") or "",
            }
        except Exception as exc:
            return {
                "provider": "http",
                "verification_id": uuid.uuid4().hex[:12],
                "status": "error",
                "valid": False,
                "message": f"外部查验失败：{exc}",
                "checked_at": checked_at,
                "invoice_number": normalized.get("invoice_number") or "",
            }

    number = "".join(str(normalized.get("invoice_number") or "").split()).upper()
    if not number:
        status, valid, message = "missing_number", False, "缺少发票号码，无法完成查验"
    elif "VOID" in number or "作废" in number:
        status, valid, message = "void", False, "发票状态为作废"
    elif number.startswith("RED") or "REDFLUSH" in number or "红冲" in number:
        status, valid, message = "red_flush", False, "发票状态为红冲"
    elif number.startswith("FAKE") or "异常" in number:
        status, valid, message = "invalid", False, "查验结果异常，请人工核对"
    else:
        status, valid, message = "verified", True, "本地模拟查验通过（未连接税局真实接口）"
    return {
        "provider": "mock",
        "verification_id": f"mock-{number[-6:] or 'none'}",
        "status": status,
        "valid": valid,
        "message": message,
        "checked_at": checked_at,
        "invoice_number": number,
    }
