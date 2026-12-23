"""生成一套「顺着演示链条」的真实票据样本。

每张票据对应一个可讲解的场景，配合应用内置企业卡交易池（storage.seed_demo_transactions）：

1. 正常合规发票   -> 匹配企业卡交易 -> 自动判定「企业卡核销」，政策 pass，跑到提交确认
2. 超额住宿结算单 -> 单笔金额 > 2000，政策 blocked，演示「超额 -> 人工复核/转审批/例外说明」
3. 字段不清晰小票 -> 模糊图片 + 缺发票号，演示「低置信度 -> 人工定位字段并补填」
4. 重复票据副本   -> 与 #1 同发票号，命中重复规则，演示「疑似重复 -> 人工确认非重复/放弃」
5. 未匹配咨询发票 -> 交易池中没有对应流水，自动判「个人垫付」，演示模式差异
6. 个人垫付打车票 -> 无企业卡流水 -> 自动判「个人垫付」，缺收款信息 blocked -> 补填后 pass
7. 企业卡核销缺流水 -> 人工切「企业卡核销」但无匹配流水，政策 blocked，演示强制匹配风控

运行：python scripts/generate_demo_fixtures.py
输出目录：samples/demo/
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples" / "demo"
FONT = Path("C:/Windows/Fonts/msyh.ttc") if Path("C:/Windows/Fonts/msyh.ttc").exists() else Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
BOLD_FONT = Path("C:/Windows/Fonts/msyhbd.ttc") if Path("C:/Windows/Fonts/msyhbd.ttc").exists() else Path("/System/Library/Fonts/STHeiti Medium.ttc")


def ensure_dirs() -> None:
    OUT.mkdir(parents=True, exist_ok=True)


def write_text(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")


def register_pdf_fonts() -> str:
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


def draw_pdf_receipt(
    path: Path,
    title: str,
    rows: list[tuple[str, str]],
    items: list[tuple[str, str, str]],
    *,
    footer: str = "本文件为企业报销附件，信息来自电子订单系统。",
) -> None:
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
    c.drawString(margin, 66, footer)
    c.save()


def draw_faint_receipt_image(path: Path, title: str, lines: list[str], *, width: int = 720) -> None:
    """故意生成一张“字段不清晰”的小票：低对比度浅灰字 + 轻微模糊 + 背景噪点。"""
    font = ImageFont.truetype(str(FONT), 22)
    font_small = ImageFont.truetype(str(FONT), 19)
    font_bold = ImageFont.truetype(str(BOLD_FONT), 26)
    height = 130 + len(lines) * 34
    image = Image.new("RGB", (width, height), "#efeae0")
    draw = ImageDraw.Draw(image)
    # 浅色边框
    draw.rectangle([16, 16, width - 16, height - 16], outline="#cfc7b6", width=1)
    # 标题用中浅灰，模拟褪色打印
    draw.text((36, 34), title, fill="#7a736a", font=font_bold)
    y = 84
    for line in lines:
        draw.text((36, y), line, fill="#8b857b", font=font if "合计" in line else font_small)
        y += 34
    # 轻微高斯模糊，制造“看不太清”的效果
    image = image.filter(ImageFilter.GaussianBlur(radius=0.9))
    image.save(path)


def build_normal_invoice() -> None:
    """场景1：正常合规发票，匹配 tx-cloud-109（上海智造科技有限公司/109/2026-06-30）。"""
    rows = [
        ("凭证编号:", "EC-20260630-1901"),
        ("发票代码:", "DZ202606300112"),
        ("发票号码:", "ZY202606300156"),
        ("开票日期:", "2026年06月30日"),
        ("销售方名称:", "上海智造科技有限公司"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("支付方式:", "企业卡"),
        ("金额:", "￥100.00"),
        ("税额:", "￥9.00"),
        ("价税合计:", "￥109.00"),
    ]
    write_text(
        OUT / "01_正常合规_云服务发票.txt",
        """
企业电子账单凭证
凭证编号: EC-20260630-1901
发票代码: DZ202606300112
发票号码: ZY202606300156
开票日期: 2026年06月30日
销售方名称: 上海智造科技有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 云服务订阅
金额 ￥100.00
税额 ￥9.00
价税合计 ￥109.00
支付方式: 企业卡
""",
    )
    draw_pdf_receipt(
        OUT / "01_正常合规_云服务发票.pdf",
        "企业电子账单凭证",
        rows,
        [("云服务订阅", "1 套 / 月度", "￥109.00")],
    )


def build_over_limit_invoice() -> None:
    """场景2：超额住宿，单笔 3000 > 2000 -> blocked，匹配 tx-hotel-3000（高端酒店/3000/2026-06-30）。"""
    rows = [
        ("凭证编号:", "HTL-20260630-8830"),
        ("发票代码:", "DZ202606300455"),
        ("发票号码:", "ZY202606300207"),
        ("开票日期:", "2026年06月30日"),
        ("销售方名称:", "高端酒店"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("支付方式:", "企业卡"),
        ("金额:", "￥2830.19"),
        ("税额:", "￥169.81"),
        ("价税合计:", "￥3000.00"),
    ]
    write_text(
        OUT / "02_超额_住宿结算单.txt",
        """
住宿结算单
凭证编号: HTL-20260630-8830
发票代码: DZ202606300455
发票号码: ZY202606300207
开票日期: 2026年06月30日
销售方名称: 高端酒店
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 酒店住宿费
金额 ￥2830.19
税额 ￥169.81
价税合计 ￥3000.00
支付方式: 企业卡
""",
    )
    draw_pdf_receipt(
        OUT / "02_超额_住宿结算单.pdf",
        "住宿结算单",
        rows,
        [("酒店住宿费", "3 晚", "￥3000.00")],
    )


def build_unclear_receipt() -> None:
    """场景3：字段不清晰的餐饮小票（模糊图片 + 缺发票号）-> 低置信度/人工复核。

    同时提供清晰 .txt 兜底：若现场未安装图片 OCR，可改用 txt。txt 里也故意缺少发票号码、
    并让『金额+税额 != 价税合计』（560+40=600，但打印 620）以确定性触发人工复核。
    """
    draw_faint_receipt_image(
        OUT / "03_字段不清晰_餐饮小票.png",
        "餐饮消费凭证",
        [
            "商户名称: 巷子口牛肉面馆",
            "消费日期: 2026-06-29",
            "报销人: 周岚",
            "明细: 商务宴请 6 人",
            "支付方式: 企业卡",
            "税额: ￥40.00",
            "合计: ￥620.00",
            "门店电话: 0571-8845-0032",
        ],
    )
    write_text(
        OUT / "03_字段不清晰_餐饮小票.txt",
        """
餐饮消费凭证
商户名称: 巷子口牛肉面馆
消费日期: 2026-06-29
报销人: 周岚
明细: 商务宴请 6 人
金额 ￥560.00
税额 ￥40.00
价税合计 ￥620.00
支付方式: 企业卡
""",
    )


def build_duplicate_invoice() -> None:
    """场景4：与场景1同发票号（ZY202606300156）的副本 -> 命中重复规则。"""
    rows = [
        ("凭证编号:", "EC-20260630-1901"),
        ("发票代码:", "DZ202606300112"),
        ("发票号码:", "ZY202606300156"),
        ("开票日期:", "2026年06月30日"),
        ("销售方名称:", "上海智造科技有限公司"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("支付方式:", "企业卡"),
        ("金额:", "￥100.00"),
        ("税额:", "￥9.00"),
        ("价税合计:", "￥109.00"),
    ]
    draw_pdf_receipt(
        OUT / "04_重复票据_云服务发票副本.pdf",
        "企业电子账单凭证（重复报销副本）",
        rows,
        [("云服务订阅", "1 套 / 月度", "￥109.00")],
        footer="重复报销演示副本：发票号码与 01 号票据一致，用于展示重复检测。",
    )


def build_unmatched_invoice() -> None:
    """场景5：交易池中没有对应流水 -> 政策 warning（未匹配企业卡交易）。"""
    rows = [
        ("凭证编号:", "CS-20260627-3320"),
        ("发票代码:", "DZ202606270781"),
        ("发票号码:", "ZY202606275512"),
        ("开票日期:", "2026年06月27日"),
        ("销售方名称:", "远见管理咨询（上海）有限公司"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("支付方式:", "企业卡"),
        ("金额:", "￥1283.02"),
        ("税额:", "￥76.98"),
        ("价税合计:", "￥1360.00"),
    ]
    write_text(
        OUT / "05_未匹配_咨询服务发票.txt",
        """
增值税电子普通发票
凭证编号: CS-20260627-3320
发票代码: DZ202606270781
发票号码: ZY202606275512
开票日期: 2026年06月27日
销售方名称: 远见管理咨询（上海）有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 管理咨询服务费
金额 ￥1283.02
税额 ￥76.98
价税合计 ￥1360.00
支付方式: 企业卡
""",
    )
    draw_pdf_receipt(
        OUT / "05_未匹配_咨询服务发票.pdf",
        "增值税电子普通发票",
        rows,
        [("管理咨询服务费", "1 项", "￥1360.00")],
    )


def build_personal_advance_invoice() -> None:
    """场景6：个人垫付打车票。交易池无对应企业卡流水 -> Agent 匹配失败 -> 自动判「个人垫付」。

    个人垫付默认缺「报销人 + 收款账户 + 开户行」信息，政策 blocked；
    人工在右侧补填收款信息后重新校验即可 pass 并走到提交确认。
    金额 456 < 交通出行阈值 800，且 < 单笔上限 2000，只为演示报销模式差异，不触发其它拦截。
    """
    rows = [
        ("凭证编号:", "TX-20260703-6621"),
        ("发票代码:", "DZ202607030066"),
        ("发票号码:", "ZY202607036621"),
        ("开票日期:", "2026年07月03日"),
        ("销售方名称:", "青柠出行科技有限公司"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("消费类别:", "交通出行"),
        ("支付方式:", "个人微信支付"),
        ("金额:", "￥456.00"),
        ("税额:", "￥0.00"),
        ("价税合计:", "￥456.00"),
    ]
    write_text(
        OUT / "06_个人垫付_网约车行程单.txt",
        """
网约车电子行程发票
凭证编号: TX-20260703-6621
发票代码: DZ202607030066
发票号码: ZY202607036621
开票日期: 2026年07月03日
销售方名称: 青柠出行科技有限公司
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 跨城商务用车
消费类别: 交通出行
金额 ￥456.00
税额 ￥0.00
价税合计 ￥456.00
支付方式: 个人微信支付
备注: 员工先行垫付，凭本行程单申请个人垫付报销
""",
    )
    draw_pdf_receipt(
        OUT / "06_个人垫付_网约车行程单.pdf",
        "网约车电子行程发票",
        rows,
        [("跨城商务用车", "2 趟 / 出差", "￥456.00")],
        footer="个人垫付演示样本：交易池无企业卡流水，Agent 将自动判定为个人垫付。",
    )


def build_corporate_unmatched_invoice() -> None:
    """场景7：企业卡核销但缺流水。默认自动判「个人垫付」，人工手动切到「企业卡核销」演示强制匹配。

    切到企业卡核销后，因交易池没有对应流水，政策 blocked（「企业卡核销需匹配到企业卡交易记录」），
    演示风控：要么重新匹配/补录企业卡流水，要么改回个人垫付。
    金额 680 < 办公/云服务阈值 1500，且 < 单笔上限 2000，字段完整避免触发其它拦截。
    """
    rows = [
        ("凭证编号:", "OF-20260704-7788"),
        ("发票代码:", "DZ202607040778"),
        ("发票号码:", "ZY202607047788"),
        ("开票日期:", "2026年07月04日"),
        ("销售方名称:", "格物办公用品商行"),
        ("购买方名称:", "杭州澄川智能科技有限公司"),
        ("纳税人识别号:", "91330100MA7ZP0000Q"),
        ("消费类别:", "办公/云服务"),
        ("支付方式:", "企业卡"),
        ("金额:", "￥641.51"),
        ("税额:", "￥38.49"),
        ("价税合计:", "￥680.00"),
    ]
    write_text(
        OUT / "07_企业卡核销_缺流水办公采购.txt",
        """
增值税电子专用发票
凭证编号: OF-20260704-7788
发票代码: DZ202607040778
发票号码: ZY202607047788
开票日期: 2026年07月04日
销售方名称: 格物办公用品商行
购买方名称: 杭州澄川智能科技有限公司
纳税人识别号: 91330100MA7ZP0000Q
项目名称: 办公桌椅及耗材
消费类别: 办公/云服务
金额 ￥641.51
税额 ￥38.49
价税合计 ￥680.00
支付方式: 企业卡
""",
    )
    draw_pdf_receipt(
        OUT / "07_企业卡核销_缺流水办公采购.pdf",
        "增值税电子专用发票",
        rows,
        [("办公桌椅及耗材", "1 批", "￥680.00")],
        footer="企业卡核销演示样本：交易池暂无对应流水，切换企业卡核销后将被强制匹配规则拦截。",
    )


def build_guide() -> None:
    guide = """
# 演示票据清单（顺着演示链条）

先在首页「演示数据」里点“重置演示数据 → 生成交易池”，再按下表逐张上传演示。
每张票据对应一个可讲解的场景，覆盖：读取 → 匹配 → 政策(pass/warning/blocked) → 人工复核 → 提交确认 → 留痕。

| 顺序 | 文件 | 场景 | Agent 预期结果 | 演示讲解要点 |
| ---- | ---- | ---- | -------------- | ------------ |
| 1 | `01_正常合规_云服务发票.pdf` | 正常合规发票 | 匹配 tx-cloud-109 → 自动判「企业卡核销」，政策 pass，跑到提交确认 | 一键自主跑完全链，批准后 Playwright 提交并留痕（截图/日志/审计） |
| 2 | `02_超额_住宿结算单.pdf` | 单笔金额 3000 超 2000 上限 | 匹配 tx-hotel-3000，政策 blocked（超额） | Agent 标红停下，人工复核卡可“转交审批 / 说明例外原因”，例外放行后可重新校验 |
| 3 | `03_字段不清晰_餐饮小票.png` | 模糊小票、缺发票号、金额对不上 | 低置信度 + 校验异常 → 转人工复核 | 快照放大原件对照，人工“定位字段”补填/更正后“保存并让 Agent 重新评估” |
| 4 | `04_重复票据_云服务发票副本.pdf` | 与 01 同发票号 | 命中重复规则 → blocked（疑似重复） | 人工复核卡“查看原记录 / 确认非重复继续 / 放弃本张”，展示风控 |
| 5 | `05_未匹配_咨询服务发票.pdf` | 交易池无对应流水 | 匹配失败 → 自动判「个人垫付」 | 讲解自动判定逻辑：无企业卡流水即默认个人垫付；可对比切换为企业卡核销的差异 |
| 6 | `06_个人垫付_网约车行程单.pdf` | 员工个人垫付、无企业卡流水 | 自动判「个人垫付」→ 缺收款信息 blocked → 补填后 pass → 提交确认 | 右栏填「报销人 + 收款账户号 + 开户行/渠道」，展示个人垫付免匹配但强制收款信息 |
| 7 | `07_企业卡核销_缺流水办公采购.pdf` | 应走企业卡核销但交易池缺流水 | 默认自动判个人垫付；人工切「企业卡核销」→ blocked（需匹配企业卡交易） | 演示模式切换与企业卡核销强制匹配风控：重新匹配/补录流水，或改回个人垫付 |

## 报销模式演示（本轮新增能力）

- 系统有两种报销模式，Agent 依匹配结果**自动判定**、人工可随时在右侧切换：
  - 企业卡核销 corporate：**必须匹配企业卡交易**，未匹配 → blocked。
  - 个人垫付 personal：**免匹配**，但**必须填报销人 + 收款账户号 + 开户行/渠道**，缺失 → blocked。
- 匹配成功 → 自动判企业卡核销（见 #1）；匹配失败 → 自动判个人垫付（见 #5、#6）。人工手动切换后即锁定，不再被自动判定覆盖。
- #6 走完整个人垫付闭环（自动判定 → 缺信息拦截 → 补填 → 通过）；#7 演示手动切企业卡核销触发强制匹配拦截。

## 说明

- `.pdf` 为主用样本（可内联预览）。`.txt` 是同内容的兜底：若现场图片 OCR 不可用，第 3 张可改用 `03_字段不清晰_餐饮小票.txt`。
- 第 3 张的 `.txt` 故意让「金额 560 + 税额 40 ≠ 价税合计 620」，用于确定性触发“金额与税额之和不等于价税合计”的人工复核；图片版则演示 OCR 低置信度。
- 第 2、4 张属于「必拦截」样本，用于展示 Agent 不会盲目提交；第 1、6 张是能走到真实提交的样本（6 需先补收款信息）。
- 金额上限 2000 元、类别阈值（餐饮 300 / 交通出行 800 / 办公·云服务 1500）、重复规则与报销模式校验均来自 `app/policy.py`，如调整阈值/规则请同步更新本清单。
"""
    write_text(OUT / "演示票据清单.md", guide)


def main() -> None:
    ensure_dirs()
    build_normal_invoice()
    build_over_limit_invoice()
    build_unclear_receipt()
    build_duplicate_invoice()
    build_unmatched_invoice()
    build_personal_advance_invoice()
    build_corporate_unmatched_invoice()
    build_guide()
    print(f"Generated demo fixtures under {OUT}")


if __name__ == "__main__":
    main()
