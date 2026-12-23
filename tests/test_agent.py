import json
from types import SimpleNamespace

from app.agent import (
    ALLOWED_AGENT_TOOLS,
    HIGH_IMPACT_TOOLS,
    ExpenseAgent,
    build_rule_based_plan,
    parse_agent_plan,
    summarize_tool_output,
    tool_display_name,
    validate_agent_action,
)
from app.config import Settings


class FakeToolCall:
    def __init__(self, call_id: str, name: str, arguments: dict):
        self.id = call_id
        self.type = "function"
        self.function = SimpleNamespace(name=name, arguments=json.dumps(arguments))


class FakeMessage:
    def __init__(self, content: str = "", tool_calls=None, reasoning_content: str | None = None):
        self.content = content
        self.tool_calls = tool_calls or []
        self.reasoning_content = reasoning_content


class FakeResponse:
    def __init__(self, message: FakeMessage):
        self.choices = [SimpleNamespace(message=message)]


def build_fake_openai(responses):
    """构造一个假 OpenAI 客户端类，按顺序回放 responses，并记录每次调用的 messages。"""

    calls: list[dict] = []

    class FakeCompletions:
        def create(self, **kwargs):
            # `messages` 是调用方持续原地 append 的同一个列表对象，必须在这里拍快照，
            # 否则后续回合的追加会"污染"我们已经记录下来的历史请求。
            snapshot = {**kwargs, "messages": [dict(m) for m in kwargs["messages"]]}
            calls.append(snapshot)
            index = len(calls) - 1
            item = responses[index]
            if isinstance(item, Exception):
                raise item
            return item

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.chat = FakeChat()

    return FakeClient, calls


def build_executor(behaviors: dict[str, dict]):
    """behaviors: tool_name -> step dict（status/output/error），executed 记录真实调用顺序。"""

    executed: list[dict] = []

    def executor(action: dict) -> dict:
        executed.append(action)
        return behaviors.get(action["tool_name"], {"status": "completed", "output": {}, "error": ""})

    return executor, executed


def test_parse_agent_plan_invalid_json_falls_back_to_human_review():
    plan = parse_agent_plan("not json")

    assert plan.goal == "安全处理当前票据"
    assert plan.risk_level == "high"
    assert plan.human_confirmation_required is True
    assert plan.next_actions[0].tool_name == "request_human_review"
    assert "无法解析" in plan.public_rationale


def test_rule_based_plan_runs_safe_pipeline_then_waits_for_submit_confirmation():
    document = {
        "validation": {"valid": True, "errors": [], "warnings": []},
        "fields": {
            "seller_name": "上海智造科技有限公司",
            "issue_date": "2026-06-30",
            "total_amount": 109.0,
            "category": "办公/云服务",
            "confidence": 0.92,
        },
        "field_confidence": {
            "seller_name": 0.92,
            "issue_date": 0.9,
            "total_amount": 0.91,
            "category": 0.88,
        },
        "match_result": {},
        "policy_status": "unchecked",
        "status": "ready",
    }

    plan = build_rule_based_plan(document)

    assert [action.tool_name for action in plan.next_actions] == [
        "match_transaction",
        "policy_check",
        "prepare_browser_submission",
        "submit_expense_form",
    ]
    assert plan.human_confirmation_required is True
    assert plan.next_actions[-1].requires_confirmation is True
    assert plan.risk_level == "medium"


def test_validate_agent_action_rejects_non_whitelisted_tools():
    action = {"tool_name": "delete_database", "arguments": {}, "reason": "bad"}

    result = validate_agent_action(action)

    assert result.allowed is False
    assert result.tool_name == "delete_database"
    assert "不在白名单" in result.error
    assert "delete_database" not in ALLOWED_AGENT_TOOLS
    assert HIGH_IMPACT_TOOLS == {"submit_expense_form"}


def test_summarize_tool_output_turns_results_into_public_agent_sentences():
    match_summary = summarize_tool_output(
        "match_transaction",
        {
            "matched": True,
            "score": 0.94,
            "transaction": {"merchant": "上海智造科技有限公司", "amount": 109.0},
            "reasons": ["商户一致", "金额一致"],
        },
    )
    policy_summary = summarize_tool_output(
        "policy_check",
        {
            "status": "blocked",
            "blockers": ["单笔金额超过 2000.00 元"],
            "warnings": ["未匹配企业卡交易"],
        },
    )
    submit_summary = summarize_tool_output("submit_expense_form", {"message": "高影响动作等待人工确认"})

    assert match_summary == "我找到一笔匹配度 94% 的企业卡交易：上海智造科技有限公司，金额 109.00。"
    assert policy_summary == "政策校验已拦截：单笔金额超过 2000.00 元。"
    assert submit_summary == "这一步涉及真实提交，需要你确认后我才能继续。"


def test_tool_display_name_maps_known_tools_to_chinese():
    assert tool_display_name("match_transaction") == "匹配企业卡交易"
    assert tool_display_name("policy_check") == "执行报销政策校验"
    assert tool_display_name("submit_expense_form") == "浏览器提交报销表单"
    assert tool_display_name("unknown_tool") == "unknown_tool"


def test_rule_based_plan_routes_low_confidence_receipts_to_human_review():
    document = {
        "validation": {"valid": False, "errors": ["销售方/商户缺失"], "warnings": []},
        "fields": {
            "seller_name": "",
            "issue_date": "",
            "total_amount": 42.5,
            "category": "",
            "confidence": 0.2,
        },
        "field_confidence": {
            "seller_name": 0.2,
            "issue_date": 0.2,
            "total_amount": 0.7,
            "category": 0.2,
        },
        "policy_status": "unchecked",
        "status": "needs_review",
    }

    plan = build_rule_based_plan(document)

    assert [action.tool_name for action in plan.next_actions] == ["request_human_review"]
    assert plan.risk_level == "high"
    assert plan.human_confirmation_required is True


def test_rule_based_plan_routes_invoice_low_confidence_line_items_to_human_review():
    document = {
        "validation": {"valid": True, "errors": [], "warnings": []},
        "fields": {
            "document_type": "发票",
            "seller_name": "上海智造科技有限公司",
            "issue_date": "2026-06-30",
            "total_amount": 109.0,
            "category": "办公/云服务",
            "line_items": [],
            "confidence": 0.91,
        },
        "field_confidence": {
            "seller_name": 0.92,
            "issue_date": 0.9,
            "total_amount": 0.91,
            "category": 0.88,
            "line_items": 0.22,
        },
        "policy_status": "pass",
        "status": "ready",
    }

    plan = build_rule_based_plan(document)

    assert [action.tool_name for action in plan.next_actions] == ["request_human_review"]
    assert "置信度" in plan.public_rationale


def test_react_loop_threads_reasoning_content_and_feeds_real_tool_results(monkeypatch):
    responses = [
        FakeResponse(
            FakeMessage(
                tool_calls=[FakeToolCall("call_1", "match_transaction", {})],
                reasoning_content="第一轮思考：先匹配企业卡交易",
            )
        ),
        FakeResponse(
            FakeMessage(
                tool_calls=[FakeToolCall("call_2", "policy_check", {})],
                reasoning_content="第二轮思考：交易已匹配，接下来做政策校验",
            )
        ),
        FakeResponse(
            FakeMessage(
                content=json.dumps(
                    {
                        "goal": "完成安全动作链",
                        "observations": ["闭环执行完成"],
                        "risk_level": "low",
                        "public_rationale": "匹配与政策校验均已通过。",
                    },
                    ensure_ascii=False,
                )
            )
        ),
    ]
    fake_client_cls, calls = build_fake_openai(responses)
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor(
        {
            "match_transaction": {"status": "completed", "output": {"matched": True, "transaction_id": "tx-1"}},
            "policy_check": {"status": "completed", "output": {"status": "pass"}},
        }
    )

    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    result = agent.run_react_loop({"document": {}}, executor)

    assert result.fallback is False
    assert [action["tool_name"] for action in executed] == ["match_transaction", "policy_check"]
    assert result.plan.source == "deepseek-react-final"
    assert result.plan.goal == "完成安全动作链"

    # 第二次请求必须原样带回第一轮 assistant 消息的 reasoning_content（DeepSeek 工具调用规范要求）
    second_request_messages = calls[1]["messages"]
    assistant_messages = [m for m in second_request_messages if m.get("role") == "assistant"]
    assert assistant_messages[-1]["reasoning_content"] == "第一轮思考：先匹配企业卡交易"

    # 工具真实结果必须以 tool 角色回灌，而不是模型凭空编造
    tool_messages = [m for m in second_request_messages if m.get("role") == "tool"]
    assert json.loads(tool_messages[0]["content"]) == {"matched": True, "transaction_id": "tx-1"}


def test_react_loop_stops_and_waits_for_confirmation_on_high_impact_tool(monkeypatch):
    responses = [
        FakeResponse(FakeMessage(tool_calls=[FakeToolCall("call_1", "submit_expense_form", {})]))
    ]
    fake_client_cls, calls = build_fake_openai(responses)
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor(
        {"submit_expense_form": {"status": "pending_confirmation", "output": {}, "error": ""}}
    )
    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    result = agent.run_react_loop({"document": {}}, executor)

    assert len(calls) == 1, "命中高影响动作后不应再追问模型"
    assert [action["tool_name"] for action in executed] == ["submit_expense_form"]
    assert result.fallback is False
    assert result.plan.human_confirmation_required is True
    assert result.plan.next_actions[0].tool_name == "submit_expense_form"
    assert result.plan.source == "deepseek-react-loop"


def test_react_loop_feeds_tool_failure_back_to_model_for_self_correction(monkeypatch):
    responses = [
        FakeResponse(FakeMessage(tool_calls=[FakeToolCall("call_1", "match_transaction", {})])),
        FakeResponse(FakeMessage(tool_calls=[FakeToolCall("call_2", "request_human_review", {"reason": "匹配服务异常"})])),
        FakeResponse(
            FakeMessage(
                content=json.dumps(
                    {
                        "goal": "转人工复核",
                        "observations": [],
                        "risk_level": "high",
                        "public_rationale": "匹配失败已转人工。",
                    }
                )
            )
        ),
    ]
    fake_client_cls, calls = build_fake_openai(responses)
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor(
        {
            "match_transaction": {"status": "failed", "output": {}, "error": "匹配服务暂时不可用"},
            "request_human_review": {"status": "completed", "output": {"message": "已转人工"}},
        }
    )

    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    result = agent.run_react_loop({"document": {}}, executor)

    assert [action["tool_name"] for action in executed] == ["match_transaction", "request_human_review"]
    second_request_messages = calls[1]["messages"]
    tool_messages = [m for m in second_request_messages if m.get("role") == "tool"]
    assert "匹配服务暂时不可用" in tool_messages[0]["content"]
    assert result.fallback is False
    assert result.plan.goal == "转人工复核"


def test_react_loop_falls_back_to_rules_when_deepseek_call_raises(monkeypatch):
    fake_client_cls, _ = build_fake_openai([RuntimeError("网络超时")])
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor({})
    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    result = agent.run_react_loop({"document": {}}, executor)

    assert result.fallback is True
    assert "网络超时" in result.fallback_reason
    assert executed == []


def test_react_loop_forces_human_review_when_step_budget_exceeded(monkeypatch):
    responses = [
        FakeResponse(FakeMessage(tool_calls=[FakeToolCall(f"call_{i}", "match_transaction", {})]))
        for i in range(5)
    ]
    fake_client_cls, calls = build_fake_openai(responses)
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor(
        {"match_transaction": {"status": "completed", "output": {"matched": False}}}
    )
    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    result = agent.run_react_loop({"document": {}}, executor, max_steps=2)

    assert len(calls) == 2, "达到步数上限后必须停止追问模型"
    assert len(executed) == 2
    assert result.fallback is False
    assert result.plan.source == "deepseek-react-loop-budget-exceeded"
    assert result.plan.next_actions[0].tool_name == "request_human_review"
    assert result.plan.human_confirmation_required is True


def test_react_loop_stream_yields_events_in_order_without_reasoning_content(monkeypatch):
    responses = [
        FakeResponse(
            FakeMessage(
                tool_calls=[FakeToolCall("call_1", "match_transaction", {})],
                reasoning_content="内部思考，不应出现在事件里",
            )
        ),
        FakeResponse(
            FakeMessage(
                content=json.dumps(
                    {
                        "goal": "完成安全动作链",
                        "observations": [],
                        "risk_level": "low",
                        "public_rationale": "匹配已通过。",
                    }
                )
            )
        ),
    ]
    fake_client_cls, _ = build_fake_openai(responses)
    monkeypatch.setattr("openai.OpenAI", fake_client_cls)

    executor, executed = build_executor(
        {"match_transaction": {"status": "completed", "output": {"matched": True}}}
    )
    agent = ExpenseAgent(Settings(llm_api_key="fake-key"))
    events = list(agent.run_react_loop_stream({"document": {}}, executor))

    event_types = [event["type"] for event in events]
    assert event_types == [
        "thinking_started",
        "thinking_done",
        "tool_call_started",
        "tool_call_finished",
        "thinking_started",
        "final_answer",
        "result",
    ]
    assert [action["tool_name"] for action in executed] == ["match_transaction"]

    # 事件里绝不能出现原始思维链内容，只有内部 messages 列表可以携带它
    serialized = json.dumps(events, ensure_ascii=False, default=str)
    assert "内部思考，不应出现在事件里" not in serialized

    result_event = events[-1]
    assert result_event["result"].plan.source == "deepseek-react-final"
    assert result_event["result"].plan.goal == "完成安全动作链"
