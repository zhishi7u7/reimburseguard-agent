from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

from .schemas import normalize_fields, parse_number


def _similarity(left: str, right: str) -> float:
    left = left.strip().lower()
    right = right.strip().lower()
    if not left or not right:
        return 0.0
    if left in right or right in left:
        return 1.0
    return SequenceMatcher(None, left, right).ratio()


def score_transaction_match(
    fields: dict[str, Any], candidates: list[dict[str, Any]]
) -> dict[str, Any]:
    data = normalize_fields(fields)
    best: dict[str, Any] | None = None
    best_score = 0.0
    best_reasons: list[str] = []

    for candidate in candidates:
        reasons: list[str] = []
        score = 0.0
        merchant_score = _similarity(data["seller_name"], str(candidate.get("merchant") or ""))
        score += merchant_score * 0.35
        if merchant_score >= 0.9:
            reasons.append("商户一致")
        elif merchant_score >= 0.55:
            reasons.append("商户相似")

        amount = parse_number(candidate.get("amount"))
        total = data.get("total_amount")
        if amount is not None and total is not None:
            diff = abs(amount - total)
            if diff <= 0.02:
                score += 0.4
                reasons.append("金额一致")
            elif diff <= 5:
                score += 0.22
                reasons.append("金额接近")

        transaction_date = str(candidate.get("transaction_date") or "")
        if transaction_date and data["issue_date"]:
            if transaction_date == data["issue_date"]:
                score += 0.2
                reasons.append("日期一致")
            elif transaction_date[:7] == data["issue_date"][:7]:
                score += 0.08
                reasons.append("同月交易")

        if data["category"] and data["category"] == str(candidate.get("category") or ""):
            score += 0.05
            reasons.append("类别一致")

        score = round(min(score, 1.0), 2)
        if score > best_score:
            best = candidate
            best_score = score
            best_reasons = reasons

    matched = best is not None and best_score >= 0.72
    if not best_reasons:
        best_reasons = ["未找到商户/金额/日期足够接近的交易"]
    return {
        "matched": matched,
        "score": best_score,
        "transaction": best if matched else None,
        "candidate": best,
        "reasons": best_reasons,
    }

