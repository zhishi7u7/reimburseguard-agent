import json
import sys
from types import SimpleNamespace

from app.config import Settings
from app.extraction import fallback_extract_fields, parse_llm_json
from app.llm import FieldExtractor


def test_fallback_extracts_invoice_fields_from_ocr_text():
    text = """
    增值税电子普通发票
    发票代码: 044002100111
    发票号码: 12345678
    开票日期: 2026年06月30日
    销售方名称: 上海智造科技有限公司
    购买方名称: 智票科技工作室
    纳税人识别号: 91310000MA1TEST88X
    金额 ￥100.00
    税额 ￥9.00
    价税合计 ￥109.00
    项目名称: 云服务费
    """

    fields = fallback_extract_fields(text)

    assert fields["document_type"] == "发票"
    assert fields["seller_name"] == "上海智造科技有限公司"
    assert fields["invoice_code"] == "044002100111"
    assert fields["invoice_number"] == "12345678"
    assert fields["issue_date"] == "2026-06-30"
    assert fields["buyer_name"] == "智票科技工作室"
    assert fields["buyer_tax_id"] == "91310000MA1TEST88X"
    assert fields["subtotal_amount"] == 100.0
    assert fields["tax_amount"] == 9.0
    assert fields["total_amount"] == 109.0
    assert fields["category"] == "办公/云服务"
    assert fields["confidence"] >= 0.55


def test_fallback_extracts_table_style_line_items_from_pdf_text():
    text = """
    企业电子账单凭证
    发票号码:
    ZY202606300156
    开票日期:
    2026年06月30日
    销售方名称:
    上海智造科技有限公司
    价税合计:
    ￥109.00
    项目名称
    规格/数量
    金额
    云服务订阅
    1 套 / 月度
    ￥109.00
    """

    fields = fallback_extract_fields(text)

    assert fields["line_items"] == [{"name": "云服务订阅", "amount": 109.0, "quantity": None}]
    assert fields["confidence"] >= 0.55


def test_fallback_extracts_inline_table_header_line_item_from_pdf_text():
    text = """
    企业电子账单凭证
    发票代码: DZ202606300112
    发票号码: ZY202606300156
    开票日期: 2026年06月30日
    销售方名称: 上海智造科技有限公司
    价税合计: ￥109.00
    项目名称 规格/数量 金额
    云服务订阅 1 套 / 月度 ￥109.00
    """

    fields = fallback_extract_fields(text)
    assert fields["line_items"] == [{"name": "云服务订阅", "amount": 109.0, "quantity": None}]


def test_parse_llm_json_accepts_code_fenced_json():
    raw = """```json
    {
      "document_type": "小票",
      "seller_name": "城南咖啡",
      "total_amount": 42.5,
      "notes": ["缺少发票号码"]
    }
    ```"""

    parsed = parse_llm_json(raw)

    assert parsed["document_type"] == "小票"
    assert parsed["seller_name"] == "城南咖啡"
    assert parsed["total_amount"] == 42.5
    assert parsed["notes"] == ["缺少发票号码"]


def test_field_extractor_preserves_llm_field_confidence_and_retries(monkeypatch):
    calls = {"count": 0}

    class FakeCompletions:
        def create(self, **_kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                raise TimeoutError("temporary network timeout")
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "seller_name": "上海智造科技有限公司",
                                    "total_amount": 109.0,
                                    "category": "办公/云服务",
                                    "field_confidence": {
                                        "seller_name": 0.86,
                                        "total_amount": 0.94,
                                        "category": 0.72,
                                    },
                                },
                                ensure_ascii=False,
                            )
                        )
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    extractor = FieldExtractor(Settings(llm_api_key="test-key", llm_base_url="https://api.deepseek.com"))

    result = extractor.extract(
        """
        增值税电子普通发票
        销售方名称: 上海智造科技有限公司
        价税合计 ￥109.00
        项目名称: 云服务费
        """
    )

    assert calls["count"] == 2
    assert result["source"] == "llm"
    assert result["fields"]["seller_name"] == "上海智造科技有限公司"
    assert result["field_confidence"] == {
        "seller_name": 0.86,
        "total_amount": 0.94,
        "category": 0.72,
    }


def test_field_extractor_cleans_llm_output_and_keeps_rule_fallback_items(monkeypatch):
    class FakeCompletions:
        def create(self, **_kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "document_type": "增值税电子普通发票",
                                    "seller_name": "上海智造科技有限公司",
                                    "invoice_code": "EVDUP01",
                                    "invoice_number": "EVDUP01",
                                    "total_amount": 109.0,
                                    "line_items": [],
                                    "field_confidence": {
                                        "invoice_code": 0.95,
                                        "line_items": 0.4,
                                        "total_amount": 0.98,
                                    },
                                },
                                ensure_ascii=False,
                            )
                        )
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    extractor = FieldExtractor(Settings(llm_api_key="test-key", llm_base_url="https://api.deepseek.com"))

    result = extractor.extract(
        """
        增值税电子普通发票
        销售方名称：上海智造科技有限公司
        发票号码：EVDUP01
        开票日期：2026-12-14
        消费类别：办公/云服务
        项目名称：云服务费
        金额 ￥100.00
        税额 ￥9.00
        价税合计 ￥109.00
        """
    )

    fields = result["fields"]
    assert fields["document_type"] == "发票"
    assert fields["invoice_number"] == "EVDUP01"
    assert fields["invoice_code"] == ""
    assert fields["line_items"]
    assert "invoice_code" not in result["field_confidence"]
    assert "line_items" not in result["field_confidence"]
