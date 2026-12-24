from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

from .config import Settings
from .intelligence import low_fields_requiring_review
from .llm import build_llm_request_options, create_chat_completion_with_retry, record_llm_usage


SAFE_AGENT_TOOLS = {
    "extract_fields",
    "match_transaction",
    "policy_check",
    "request_human_review",
    "prepare_browser_submission",
}
HIGH_IMPACT_TOOLS = {"submit_expense_form"}
ALLOWED_AGENT_TOOLS = SAFE_AGENT_TOOLS | HIGH_IMPACT_TOOLS


@dataclass
class AgentAction:
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    requires_confirmation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "reason": self.reason,
            "requires_confirmation": self.requires_confirmation,
        }


@dataclass
class AgentPlan:
    goal: str
    observations: list[str]
    risk_level: str
    next_actions: list[AgentAction]
    human_confirmation_required: bool
    public_rationale: str
    source: str = "rules"

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "observations": self.observations,
            "risk_level": self.risk_level,
            "next_actions": [action.to_dict() for action in self.next_actions],
            "human_confirmation_required": self.human_confirmation_required,
            "public_rationale": self.public_rationale,
            "source": self.source,
        }


@dataclass
class LoopResult:
    """观察-思考-行动闭环的最终结果。

    `fallback=True` 表示 DeepSeek 调用本身失败（网络/鉴权/协议错误等），
    调用方应改用 `build_rule_based_plan` 现有的确定性兜底路径。
    `fallback=False` 时 `plan` 始终有效，可能是「已产生最终结论」或
    「命中高影响动作，等待人工确认」或「达到步数上限，转人工复核」。
    """

    plan: AgentPlan
    fallback: bool = False
    fallback_reason: str = ""


@dataclass
class ActionValidation:
    allowed: bool
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    requires_confirmation: bool = False
    error: str = ""


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def validate_agent_action(action: dict[str, Any] | AgentAction) -> ActionValidation:
    if isinstance(action, AgentAction):
        raw = action.to_dict()
    else:
        raw = action or {}
    tool_name = str(raw.get("tool_name") or raw.get("name") or "").strip()
    arguments = raw.get("arguments") or raw.get("args") or {}
    if not isinstance(arguments, dict):
        return ActionValidation(False, tool_name, error="工具参数必须是 JSON 对象")
    if tool_name not in ALLOWED_AGENT_TOOLS:
        return ActionValidation(False, tool_name, arguments, error=f"工具 {tool_name or '<empty>'} 不在白名单")
    requires_confirmation = bool(raw.get("requires_confirmation")) or tool_name in HIGH_IMPACT_TOOLS
    return ActionValidation(
        True,
        tool_name,
        arguments,
        str(raw.get("reason") or raw.get("rationale") or "").strip(),
        requires_confirmation,
    )


def parse_agent_plan(raw: str | dict[str, Any], *, source: str = "deepseek") -> AgentPlan:
    try:
        payload = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (TypeError, ValueError):
        return _human_review_plan("无法解析 Agent JSON 输出，已转人工复核", source="rules-fallback")

    raw_actions = payload.get("next_actions") or []
    actions: list[AgentAction] = []
    for raw_action in raw_actions:
        validation = validate_agent_action(raw_action)
        if not validation.allowed:
            actions.append(
                AgentAction(
                    "request_human_review",
                    {"blocked_tool": validation.tool_name, "error": validation.error},
                    validation.error,
                    True,
                )
            )
            continue
        actions.append(
            AgentAction(
                validation.tool_name,
                validation.arguments,
                validation.reason,
                validation.requires_confirmation,
            )
        )
    if not actions:
        actions = [AgentAction("request_human_review", reason="Agent 未给出可执行动作", requires_confirmation=True)]

    risk_level = str(payload.get("risk_level") or "medium").lower()
    if risk_level not in {"low", "medium", "high"}:
        risk_level = "medium"
    return AgentPlan(
        goal=str(payload.get("goal") or "安全处理当前票据").strip(),
        observations=_string_list(payload.get("observations")),
        risk_level=risk_level,
        next_actions=actions[:6],
        human_confirmation_required=bool(payload.get("human_confirmation_required")) or any(
            action.requires_confirmation for action in actions
        ),
        public_rationale=str(payload.get("public_rationale") or "Agent 已生成受控执行计划").strip(),
        source=source,
    )


def _human_review_plan(reason: str, *, source: str = "rules") -> AgentPlan:
    return AgentPlan(
        goal="安全处理当前票据",
        observations=[reason],
        risk_level="high",
        next_actions=[AgentAction("request_human_review", {"reason": reason}, reason, True)],
        human_confirmation_required=True,
        public_rationale=reason,
        source=source,
    )


def build_rule_based_plan(document: dict[str, Any]) -> AgentPlan:
    validation = document.get("validation") or {}
    fields = document.get("fields") or {}
    confidence = document.get("field_confidence") or {}
    reimbursement_mode = str(document.get("reimbursement_mode") or "unset")
    low_fields = document.get("low_confidence_fields") or [
        key for key, value in confidence.items() if float(value or 0.0) < 0.6
    ]
    low_or_missing = [
        key
        for key in low_fields_requiring_review(fields, {"low_confidence_fields": low_fields})
        if confidence.get(key, 1.0) < 0.6 or not fields.get(key)
    ]
    if document.get("status") == "submitted":
        return _human_review_plan("票据已提交，禁止重复自动提交")
    if document.get("duplicate_of"):
        return _human_review_plan("疑似重复票据，需要人工确认")
    if validation.get("valid") is False or validation.get("errors") or low_or_missing:
        reason = "关键字段缺失或置信度偏低，需要人工复核"
        return _human_review_plan(reason)
    if document.get("policy_status") == "blocked":
        return _human_review_plan("政策 Agent 已拦截该票据，禁止自动提交")

    actions: list[AgentAction] = []
    observations = ["字段校验通过，允许执行安全工具"]
    if reimbursement_mode == "corporate":
        observations.append("当前按企业卡核销处理，提交前必须关联企业卡交易流水")
    elif reimbursement_mode == "personal":
        observations.append("当前按个人垫付报销处理，无需企业卡流水，但必须补齐报销人与收款信息")
    else:
        observations.append("报销模式尚未最终确定，优先通过交易匹配自动判定")
    match_result = document.get("match_result") or {}
    if not match_result.get("matched") and reimbursement_mode != "personal":
        actions.append(AgentAction("match_transaction", reason="先关联企业卡交易以验证真实消费"))
        observations.append("尚未匹配企业卡交易")
    if document.get("policy_status") != "pass":
        actions.append(AgentAction("policy_check", reason="提交前必须执行政策校验"))
        observations.append(f"当前政策状态为 {document.get('policy_status', 'unchecked')}")
    actions.append(AgentAction("prepare_browser_submission", reason="合规后生成提交前字段快照"))
    actions.append(AgentAction("submit_expense_form", reason="浏览器提交属于高影响动作，等待人工确认", requires_confirmation=True))
    return AgentPlan(
        goal="完成票据到网页报销表单的受控自动化处理",
        observations=observations,
        risk_level="medium",
        next_actions=actions[:6],
        human_confirmation_required=True,
        public_rationale="票据已具备自动处理条件，但浏览器提交前必须由人工确认。",
        source="rules",
    )


def build_agent_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "extract_fields",
                "description": "重新根据 OCR 文本抽取和校正票据结构化字段。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "match_transaction",
                "description": "根据商户、日期、金额匹配企业卡交易。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "policy_check",
                "description": "执行报销政策校验，判断通过、警告或拦截。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "request_human_review",
                "description": "将票据转入人工复核并给出原因。",
                "parameters": {
                    "type": "object",
                    "properties": {"reason": {"type": "string"}},
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "prepare_browser_submission",
                "description": "生成浏览器提交前的字段快照和行动计划。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "submit_expense_form",
                "description": "高影响动作：通过浏览器提交网页报销表单，必须人工确认后才能执行。",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
    ]


TOOL_DISPLAY_NAMES = {
    "extract_fields": "理解 OCR 并抽取字段",
    "match_transaction": "匹配企业卡交易",
    "policy_check": "执行报销政策校验",
    "request_human_review": "转人工复核",
    "prepare_browser_submission": "准备浏览器提交",
    "submit_expense_form": "浏览器提交报销表单",
}


def tool_display_name(tool_name: str) -> str:
    """把英文工具名映射为面向用户的中文名，供事件流与轨迹直接展示。"""

    return TOOL_DISPLAY_NAMES.get(tool_name, tool_name or "未知工具")


def summarize_tool_output(tool_name: str, output: dict[str, Any] | None) -> str:
    data = output or {}
    if tool_name == "match_transaction":
        if data.get("matched"):
            score = round(float(data.get("score") or 0) * 100)
            transaction = data.get("transaction") or {}
            merchant = str(transaction.get("merchant") or "匹配交易").strip()
            amount = transaction.get("amount")
            try:
                amount_text = f"{float(amount):.2f}"
            except (TypeError, ValueError):
                amount_text = "未知"
            return f"我找到一笔匹配度 {score}% 的企业卡交易：{merchant}，金额 {amount_text}。"
        reasons = data.get("reasons") or []
        reason = str(reasons[0]) if reasons else "未找到足够接近的企业卡交易"
        return f"我还没有找到可自动关联的企业卡交易：{reason}。"
    if tool_name == "policy_check":
        status = data.get("status") or "unchecked"
        blockers = [str(item) for item in data.get("blockers") or []]
        warnings = [str(item) for item in data.get("warnings") or []]
        if status == "blocked":
            return f"政策校验已拦截：{blockers[0] if blockers else '存在不可提交风险'}。"
        if status == "warning":
            return f"政策校验有提醒：{warnings[0] if warnings else '需要人工再看一眼'}。"
        return "政策校验通过，没有发现阻断项。"
    if tool_name == "extract_fields":
        return "我已重新抽取并校正票据字段。"
    if tool_name == "request_human_review":
        return f"我已转人工复核：{data.get('message') or data.get('reason') or '需要人工确认'}。"
    if tool_name == "prepare_browser_submission":
        return "我已准备好浏览器提交前的字段快照。"
    if tool_name == "submit_expense_form":
        return "这一步涉及真实提交，需要你确认后我才能继续。"
    return "我已完成这一步工具执行。"


REACT_SYSTEM_PROMPT = (
    "你是企业费控自动化 DeepSeek Agent，正在与后端进行多轮工具调用（观察-思考-行动闭环）。"
    "每一步你只能从白名单工具中选择一个安全动作；后端会真实执行该工具，并把结果以 tool 消息"
    "回传给你，你必须基于这个真实观察结果再决定下一步，而不是提前假设结果。"
    "报销模式必须区分：匹配到企业卡交易默认 corporate 企业卡核销；未匹配默认 personal 个人垫付；"
    "人工指定优先于自动判定。corporate 必须匹配企业卡交易，personal 不要求企业卡流水，"
    "但必须填写报销人姓名、收款账户号和开户行/渠道。"
    "如果某个工具执行失败或被拦截，请根据错误信息决定重试、更换工具或调用 request_human_review，"
    "不要重复调用同一个已经成功过的工具。"
    "invoice_code、buyer_name、buyer_tax_id、payment_method 等可选字段缺失或置信度为 0 不属于风险，"
    "不得仅因这些可选字段为空而调用 request_human_review；只有校验错误、关键字段"
    "（seller_name、issue_date、total_amount、category）缺失或低置信度、发票明细低置信度、"
    "疑似重复、政策 warning/blocked 时才需要转人工复核。"
    "当真实工具结果显示票据已完成字段抽取、交易匹配、政策校验且没有阻断风险时，"
    "你必须先调用 prepare_browser_submission 生成提交快照，然后继续调用 submit_expense_form；"
    "submit_expense_form 会由后端暂停并请求人工确认，不要只用口头建议人工确认来收尾。"
    "当你确认不需要再调用任何工具时（已经完成安全动作链，或已转人工复核），停止工具调用，"
    "直接输出严格 JSON（不要再返回 tool_calls），字段包括 goal, observations, risk_level, "
    "public_rationale。不要输出推理过程本身，只输出可以公开展示的结论。"
)


def _assistant_message_with_reasoning(message: Any) -> dict[str, Any]:
    """把 SDK 返回的 assistant 消息还原为可回传给 API 的字典。

    根据 DeepSeek 思考模式文档：一旦本轮发生了工具调用，这条 assistant 消息的
    `reasoning_content` 必须在后续所有请求中原样回传，否则会报 400。这里只在
    单次 HTTP 请求生命周期内的内存 `messages` 列表中携带该字段，循环结束后
    随请求一起丢弃，不落库、不进审计、不进页面。
    """

    tool_calls = [
        {
            "id": call.id,
            "type": call.type,
            "function": {"name": call.function.name, "arguments": call.function.arguments},
        }
        for call in (getattr(message, "tool_calls", None) or [])
    ]
    entry: dict[str, Any] = {"role": "assistant", "content": message.content or "", "tool_calls": tool_calls}
    reasoning_content = getattr(message, "reasoning_content", None)
    if reasoning_content:
        entry["reasoning_content"] = reasoning_content
    return entry


def _pending_confirmation_plan(executed_actions: list[dict[str, Any]], observations: list[str]) -> AgentPlan:
    next_actions = [
        AgentAction(
            action["tool_name"],
            action.get("arguments", {}),
            "DeepSeek-V4-Pro 在闭环中选择该高影响动作，需人工确认后才能执行",
            True,
        )
        for action in executed_actions
        if action["tool_name"] in HIGH_IMPACT_TOOLS
    ] or [AgentAction("request_human_review", reason="高影响动作等待确认", requires_confirmation=True)]
    return AgentPlan(
        goal="DeepSeek-V4-Pro 已通过多轮工具调用完成安全动作链，等待人工确认高影响动作",
        observations=observations,
        risk_level="medium",
        next_actions=next_actions,
        human_confirmation_required=True,
        public_rationale="DeepSeek-V4-Pro 已基于真实工具执行结果逐步决策，高影响动作已停止并转人工确认。",
        source="deepseek-react-loop",
    )


def _budget_exceeded_plan(observations: list[str], executed_actions: list[dict[str, Any]]) -> AgentPlan:
    reason = "DeepSeek Agent 闭环已达到最大工具调用步数上限，为防止死循环已强制转人工复核"
    return AgentPlan(
        goal="安全处理当前票据",
        observations=observations + [reason],
        risk_level="high",
        next_actions=[AgentAction("request_human_review", {"reason": reason}, reason, True)],
        human_confirmation_required=True,
        public_rationale=reason,
        source="deepseek-react-loop-budget-exceeded",
    )


class ExpenseAgent:
    def __init__(self, settings: Settings):
        self.settings = settings

    def run_react_loop(
        self,
        context: dict[str, Any],
        executor: Callable[[dict[str, Any]], dict[str, Any]],
        max_steps: int = 6,
    ) -> LoopResult:
        """观察-思考-行动闭环的同步封装：drain `run_react_loop_stream` 只取最终结果。

        对外签名和返回值保持不变，供不需要逐步进度的调用方（以及已有单测）使用。
        """

        for event in self.run_react_loop_stream(context, executor, max_steps=max_steps):
            if event["type"] == "result":
                return event["result"]
        # 理论上不会到达：生成器总会在结束前 yield 一个 "result" 事件。
        return LoopResult(plan=_budget_exceeded_plan([], []), fallback=True, fallback_reason="闭环未产生结果")

    def run_react_loop_stream(
        self,
        context: dict[str, Any],
        executor: Callable[[dict[str, Any]], dict[str, Any]],
        max_steps: int = 6,
    ) -> Iterator[dict[str, Any]]:
        """观察-思考-行动闭环，边执行边 yield 只含公开安全信息的进度事件。

        `executor(action)` 必须真实执行安全工具或记录高影响动作为待确认，并返回
        形如 `{"status": ..., "output": {...}, "error": ...}` 的 step 字典
        （main.py 中的 `execute_agent_tool` 已符合该约定，直接复用即可）。

        最后一定会 yield 一个 `{"type": "result", "result": LoopResult(...)}` 事件；
        调用方应据此判断闭环已结束。事件里绝不出现 `reasoning_content`——它只活在
        本方法内部的 `messages` 列表里，用于满足 DeepSeek 工具调用的跨轮拼接要求。
        """

        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.settings.llm_api_key, base_url=self.settings.llm_base_url)
        except Exception as exc:
            yield {"type": "result", "result": LoopResult(plan=_budget_exceeded_plan([], []), fallback=True, fallback_reason=str(exc))}
            return

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": REACT_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False, default=str)[:24000]},
        ]
        user_instruction = str(context.get("user_instruction") or "").strip()
        if user_instruction:
            messages.append({"role": "user", "content": f"用户本轮补充指令：{user_instruction}"[:4000]})
        observations: list[str] = []
        executed_actions: list[dict[str, Any]] = []

        try:
            for step_index in range(max_steps):
                yield {"type": "thinking_started", "step": step_index + 1}
                options = build_llm_request_options(self.settings, messages)
                options["tools"] = build_agent_tool_definitions()
                response = create_chat_completion_with_retry(client, options)
                record_llm_usage(response)
                message = response.choices[0].message
                tool_calls = getattr(message, "tool_calls", None) or []

                if not tool_calls:
                    plan = parse_agent_plan(message.content or "{}", source="deepseek-react-final")
                    plan.observations = observations + plan.observations
                    yield {"type": "final_answer", "step": step_index + 1, "goal": plan.goal}
                    yield {"type": "result", "result": LoopResult(plan=plan)}
                    return

                yield {
                    "type": "thinking_done",
                    "step": step_index + 1,
                    "tool_calls": [call.function.name for call in tool_calls],
                }
                messages.append(_assistant_message_with_reasoning(message))

                for tool_call in tool_calls:
                    name = tool_call.function.name
                    try:
                        arguments = json.loads(tool_call.function.arguments or "{}")
                    except ValueError:
                        arguments = {}
                    action = {"tool_name": name, "arguments": arguments}

                    yield {
                        "type": "tool_call_started",
                        "step": step_index + 1,
                        "tool_name": name,
                        "display_name": tool_display_name(name),
                    }
                    step = executor(action)
                    executed_actions.append(action)
                    yield {
                        "type": "tool_call_finished",
                        "step": step_index + 1,
                        "tool_name": name,
                        "display_name": tool_display_name(name),
                        "status": step.get("status", "unknown"),
                        "error": step.get("error", ""),
                        "summary": summarize_tool_output(name, step.get("output") or {}),
                    }

                    if name in HIGH_IMPACT_TOOLS:
                        observations.append(f"{name} 为高影响动作，已停止追问模型并转人工确认")
                        yield {"type": "waiting_confirmation", "tool_name": name}
                        yield {
                            "type": "result",
                            "result": LoopResult(plan=_pending_confirmation_plan(executed_actions, observations)),
                        }
                        return

                    observations.append(f"{name} -> {step.get('status', 'unknown')}")
                    tool_result = step.get("output") or {"error": step.get("error") or "无输出"}
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": json.dumps(tool_result, ensure_ascii=False, default=str)[:4000],
                        }
                    )
        except Exception as exc:
            yield {
                "type": "result",
                "result": LoopResult(
                    plan=_budget_exceeded_plan(observations, executed_actions),
                    fallback=True,
                    fallback_reason=str(exc),
                ),
            }
            return

        yield {"type": "budget_exceeded"}
        yield {"type": "result", "result": LoopResult(plan=_budget_exceeded_plan(observations, executed_actions))}
