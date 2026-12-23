from __future__ import annotations

import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples" / "realistic"
RECEIPTS = OUT / "receipts"
TRANSACTIONS = OUT / "transactions"
INBOX = OUT / "inbox"
FONT = Path("C:/Windows/Fonts/msyh.ttc")
BOLD_FONT = Path("C:/Windows/Fonts/msyhbd.ttc")


def ensure_dirs() -> None:
    for path in (RECEIPTS, TRANSACTIONS, INBOX):
        path.mkdir(parents=True, exist_ok=True)


def write_text(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")


def register_pdf_fonts() -> str:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


def draw_pdf_receipt(path: Path, title: str, rows: list[tuple[str, str]], items: list[tuple[str, str, str]]) -> None:
    font_name = register_pdf_fonts()
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    margin = 48
    y = height - 52

    c.setStrokeColor(colors.HexColor("#2d5f88"))
    c.setFillColor(colors.HexColor("#eef6fc"))
    c.rect(margin, y - 28, width - margin * 2, 42, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1f3b57"))
    c.setFont(font_name, 18)
    c.drawString(margin + 14, y - 12, title)

    y -= 72
    c.setFont(font_name, 10)
    c.setStrokeColor(colors.HexColor("#d5dde8"))
    for label, value in rows:
        c.setFillColor(colors.HexColor("#667085"))
        c.drawString(margin, y, label)
        c.setFillColor(colors.HexColor("#172033"))
        c.drawString(margin + 92, y, value)
        y -= 24

    y -= 10
    table_x = margin
    table_w = width - margin * 2
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.rect(table_x, y - 24, table_w, 28, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#172033"))
    c.drawString(table_x + 10, y - 14, "项目名称")
    c.drawString(table_x + 300, y - 14, "规格/数量")
    c.drawRightString(table_x + table_w - 10, y - 14, "金额")
    y -= 34
    for name, qty, amount in items:
        c.setStrokeColor(colors.HexColor("#e6ebf2"))
        c.line(table_x, y + 8, table_x + table_w, y + 8)
        c.drawString(table_x + 10, y - 6, name)
        c.drawString(table_x + 300, y - 6, qty)
        c.drawRightString(table_x + table_w - 10, y - 6, amount)
        y -= 28

    c.setStrokeColor(colors.HexColor("#d5dde8"))
    c.line(margin, 86, width - margin, 86)
    c.setFillColor(colors.HexColor("#667085"))
    c.setFont(font_name, 9)
    c.drawString(margin, 66, "客户服务: 400-820-9018    电子回单号: RCN-20260702-0391")
    c.drawString(margin, 48, "本文件为企业报销附件，信息来自电子订单系统。")
    c.save()


def draw_receipt_image(path: Path, title: str, lines: list[str], *, width: int = 760) -> None:
    font = ImageFont.truetype(str(FONT), 24)
    font_small = ImageFont.truetype(str(FONT), 20)
    font_bold = ImageFont.truetype(str(BOLD_FONT), 28)
    height = 120 + len(lines) * 36
    image = Image.new("RGB", (width, height), "#f8f4e8")
    draw = ImageDraw.Draw(image)
    draw.rectangle([16, 16, width - 16, height - 16], outline="#d8cfb9", width=2)
    draw.text((38, 38), title, fill="#1f2937", font=font_bold)
    y = 88
    for index, line in enumerate(lines):
        fill = "#111827" if index < len(lines) - 2 else "#0f5132"
        draw.text((38, y), line, fill=fill, font=font if "合计" in line or "商户" in line else font_small)
        y += 36
    image.save(path)


def build_receipts() -> None:
    cloud_text = """
企业电子账单凭证
凭证编号: EC-20260628-4819
发票代码: DZ202604281001
发票号码: ZY202606280018
开票日期: 2026年06月28日
销售方名称: 北京智联云服务有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 云服务资源包
金额 ￥1113.21
税额 ￥66.79
价税合计 ￥1180.00
支付方式: 企业卡
"""
    write_text(RECEIPTS / "2026-06-28_cloud_service_invoice.txt", cloud_text)
    draw_pdf_receipt(
        RECEIPTS / "2026-06-28_cloud_service_invoice.pdf",
        "企业电子账单凭证",
        [
            ("凭证编号:", "EC-20260628-4819"),
            ("发票代码:", "DZ202604281001"),
            ("发票号码:", "ZY202606280018"),
            ("开票日期:", "2026年06月28日"),
            ("销售方名称:", "北京智联云服务有限公司"),
            ("购买方名称:", "杭州澄川智能科技有限公司"),
            ("纳税人识别号:", "91330100MA7ZP0000Q"),
            ("支付方式:", "企业卡"),
            ("金额:", "￥1113.21"),
            ("税额:", "￥66.79"),
            ("价税合计:", "￥1180.00"),
        ],
        [("云服务资源包", "1 套 / 月度", "￥1180.00")],
    )

    ride_text = """
电子出行收据
商户名称: 城际出行服务有限公司
消费日期: 2026年06月29日
报销人: 林澈
明细: 虹桥枢纽至静安商务中心
支付方式: 企业卡
合计: ￥86.00
"""
    write_text(RECEIPTS / "2026-06-29_ride_receipt.txt", ride_text)
    draw_receipt_image(
        RECEIPTS / "2026-06-29_ride_receipt.png",
        "电子出行收据",
        [
            "商户名称: 城际出行服务有限公司",
            "消费日期: 2026年06月29日",
            "报销人: 林澈",
            "明细: 虹桥枢纽至静安商务中心",
            "支付方式: 企业卡",
            "合计: ￥86.00",
            "订单尾号: 7421    车辆服务费已结清",
        ],
    )

    meal_text = """
餐饮消费小票
商户名称: 南门里商务简餐
消费日期: 2026年06月30日
报销人: 周岚
明细: 商务套餐 4 份
支付方式: 企业卡
合计: ￥286.00
"""
    write_text(RECEIPTS / "2026-06-30_business_meal_receipt.txt", meal_text)
    draw_receipt_image(
        RECEIPTS / "2026-06-30_business_meal_receipt.png",
        "餐饮消费小票",
        [
            "商户名称: 南门里商务简餐",
            "消费日期: 2026年06月30日",
            "台号: A12    人数: 4",
            "明细: 商务套餐 4 份",
            "支付方式: 企业卡",
            "合计: ￥286.00",
            "门店电话: 0571-8891-6032",
        ],
        width=700,
    )

    hotel_text = """
住宿结算单
凭证编号: HTL-20260701-2207
发票代码: DZ202604011786
发票号码: ZY202607010027
开票日期: 2026年07月01日
销售方名称: 杭城悦庭酒店管理有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 酒店住宿费
金额 ￥2252.83
税额 ￥135.17
价税合计 ￥2388.00
支付方式: 企业卡
"""
    write_text(RECEIPTS / "2026-07-01_hotel_statement.txt", hotel_text)
    draw_pdf_receipt(
        RECEIPTS / "2026-07-01_hotel_statement.pdf",
        "住宿结算单",
        [
            ("凭证编号:", "HTL-20260701-2207"),
            ("发票代码:", "DZ202604011786"),
            ("发票号码:", "ZY202607010027"),
            ("开票日期:", "2026年07月01日"),
            ("销售方名称:", "杭城悦庭酒店管理有限公司"),
            ("购买方名称:", "杭州澄川智能科技有限公司"),
            ("纳税人识别号:", "91330100MA7ZP0000Q"),
            ("支付方式:", "企业卡"),
            ("金额:", "￥2252.83"),
            ("税额:", "￥135.17"),
            ("价税合计:", "￥2388.00"),
        ],
        [("酒店住宿费", "2 晚", "￥2388.00")],
    )


def build_transactions() -> None:
    rows = [
        ["交易编号", "交易日期", "商户", "金额", "类别", "持卡人", "摘要", "状态"],
        ["TX20260628001", "2026-06-28", "北京智联云服务有限公司", "1180.00", "办公/云服务", "林澈", "云服务资源包", "unmatched"],
        ["TX20260629003", "2026-06-29", "城际出行服务有限公司", "86.00", "交通出行", "林澈", "客户拜访交通", "unmatched"],
        ["TX20260630008", "2026-06-30", "南门里商务简餐", "286.00", "餐饮", "周岚", "商务午餐", "unmatched"],
        ["TX20260701002", "2026-07-01", "杭城悦庭酒店管理有限公司", "2388.00", "差旅住宿", "周岚", "住宿结算", "unmatched"],
        ["TX20260701009", "2026-07-01", "杭州东站停车服务中心", "48.00", "交通出行", "林澈", "停车费", "unmatched"],
    ]
    csv_path = TRANSACTIONS / "corporate_card_statement_2026-06.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerows(rows)
    json_rows = [
        {
            "id": row[0],
            "transaction_date": row[1],
            "merchant": row[2],
            "amount": float(row[3]),
            "category": row[4],
            "cardholder": row[5],
            "memo": row[6],
            "status": row[7],
        }
        for row in rows[1:]
    ]
    (TRANSACTIONS / "corporate_card_statement_2026-06.json").write_text(
        json.dumps(json_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_inbox() -> None:
    messages = [
        {
            "received_at": "2026-07-02T09:18:03+08:00",
            "from": "billing@cloud-ledger.cn",
            "subject": "6月云服务资源包账单",
            "attachment": "2026-06-28_cloud_service_invoice.pdf",
            "body": "北京智联云服务有限公司已开具企业电子账单凭证，金额 1180.00 元。",
        },
        {
            "received_at": "2026-07-02T10:06:41+08:00",
            "from": "receipt@cityride.cn",
            "subject": "城际出行服务有限公司电子出行收据",
            "attachment": "2026-06-29_ride_receipt.png",
            "body": "行程为虹桥枢纽至静安商务中心，合计 86.00 元。",
        },
        {
            "received_at": "2026-07-02T11:22:17+08:00",
            "from": "notice@yuetinghotel.cn",
            "subject": "杭城悦庭酒店住宿结算单",
            "attachment": "2026-07-01_hotel_statement.pdf",
            "body": "住宿结算单金额 2388.00 元，请按差旅政策复核。",
        },
    ]
    with (INBOX / "expense_intake_2026-07-02.jsonl").open("w", encoding="utf-8") as handle:
        for message in messages:
            handle.write(json.dumps(message, ensure_ascii=False) + "\n")


def build_expected_outcomes() -> None:
    outcomes = {
        "2026-06-28_cloud_service_invoice.pdf": {
            "merchant": "北京智联云服务有限公司",
            "amount": 1180.0,
            "category": "办公/云服务",
            "expected_policy": "pass",
            "expected_match": "TX20260628001",
        },
        "2026-06-29_ride_receipt.png": {
            "merchant": "城际出行服务有限公司",
            "amount": 86.0,
            "category": "交通出行",
            "expected_policy": "warning",
            "expected_match": "TX20260629003",
        },
        "2026-06-30_business_meal_receipt.png": {
            "merchant": "南门里商务简餐",
            "amount": 286.0,
            "category": "餐饮",
            "expected_policy": "warning",
            "expected_match": "TX20260630008",
        },
        "2026-07-01_hotel_statement.pdf": {
            "merchant": "杭城悦庭酒店管理有限公司",
            "amount": 2388.0,
            "category": "差旅住宿",
            "expected_policy": "blocked",
            "expected_match": "TX20260701002",
        },
    }
    (OUT / "expected_outcomes.json").write_text(
        json.dumps(outcomes, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_readme() -> None:
    readme = """
# Realistic Expense Fixture Pack

This pack contains generated business expense artifacts for local validation:

- receipt PDFs with extractable text
- receipt images for OCR and UI inspection
- corporate card transaction exports
- inbox intake metadata
- expected matching and policy outcomes

Visible artifacts avoid words like demo or sample. Company names, account-like IDs,
and receipt numbers are generated for local training and validation.
"""
    write_text(OUT / "README.md", readme)


def main() -> None:
    ensure_dirs()
    build_receipts()
    build_transactions()
    build_inbox()
    build_expected_outcomes()
    build_readme()
    print(f"Generated realistic fixtures under {OUT}")


if __name__ == "__main__":
    main()
