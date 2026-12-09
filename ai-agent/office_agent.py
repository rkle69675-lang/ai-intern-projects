"""
Enterprise Office Multi-Tool AI Agent (LangGraph StateGraph + DeepSeek API)

An enterprise office assistant built with an explicit LangGraph ``StateGraph``:
    agent -> validate_params -> (clarify | tools) -> (agent | fallback)

Integrated tools (Function Calling / JSON Schema):
- search_kb: Search internal enterprise knowledge base documents
- schedule_task: Create office schedules / reminders with timestamp validation
- summarize_doc: Generate structured bullet summaries for internal documents
- query_ticket: Look up IT / HR / approval ticket status by ticket ID

Key reliability mechanisms:
- Parameter validation node before tool execution to block hallucinated placeholders
  and route missing-argument turns to the ``clarify`` branch
- Explicit ``recursion_limit`` and consecutive tool-exception ``fallback`` node
- Multi-turn context persistence via ``MemorySaver`` checkpointer
- Built-in 30-scenario evaluation benchmark runner (``--eval``) and offline ``--selftest``

Run:
    export DEEPSEEK_API_KEY="sk-..."
    python office_agent.py
    python office_agent.py --selftest   # offline tool + StateGraph verification (no API key)
    python office_agent.py --eval       # run 30-case office benchmark (uses API key if set)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, TypedDict

DEFAULT_RECURSION_LIMIT = 8
MAX_TOOL_ERRORS = 3
BENCHMARK_FILE = Path(__file__).with_name("eval_30_cases.json")

_PLACEHOLDER_VALUES = {
    "",
    "none",
    "null",
    "n/a",
    "na",
    "unknown",
    "tbd",
    "未知",
    "待确认",
    "未提供",
    "未指定",
    "文档",
    "内部文档",
    "某文档",
    "工单号",
    "单号",
    "日程",
    "待定",
}

# --------------------------------------------------------------------------- #
# Mock enterprise backend data (knowledge base, documents, schedules, tickets)
# --------------------------------------------------------------------------- #
_KNOWLEDGE_BASE = [
    {
        "id": "KB-01",
        "category": "财务报销",
        "title": "差旅与日常费用报销规范",
        "keywords": ["报销", "差旅", "发票", "住宿", "交通", "打车", "补贴"],
        "content": (
            "差旅报销需在返程后 15 个工作日内提交 OA 审批并附增值税电子普通发票；"
            "一线城市住宿标准为 550 元/晚，市内加班打车需 21:30 后发车记录方可报销。"
        ),
    },
    {
        "id": "KB-02",
        "category": "IT运维",
        "title": "远程办公 VPN 与内网访问指南",
        "keywords": ["vpn", "远程", "内网", "连接", "证书", "mfa", "登录"],
        "content": (
            "远程接入公司内网请使用企业统一 VPN 客户端（网关 vpn.corp.example.com），"
            "首次登录需绑定企业微信 MFA 动态口令；若提示证书过期，请在自助门户申请续期。"
        ),
    },
    {
        "id": "KB-03",
        "category": "人事考勤",
        "title": "年假、调休与弹性考勤制度",
        "keywords": ["年假", "请假", "考勤", "调休", "打卡", "迟到", "弹性"],
        "content": (
            "研发岗位实行弹性打卡（上班窗口 09:00-10:30，工时满 8 小时即可）；"
            "法定年假满一年享 5 天，未休年假可顺延至次年 3 月 31 日前使用。"
        ),
    },
    {
        "id": "KB-04",
        "category": "研发流程",
        "title": "生产环境发布与变更 SOP",
        "keywords": ["发布", "上线", "变更", "回滚", "生产", "sop", "审批"],
        "content": (
            "常规版本发布窗口为每周二、周四 14:00-17:00，上线前须通过 CI 全量单测、"
            "代码评审（至少 1 名 Owner Approve）并在变更单填写 5 分钟快速回滚方案。"
        ),
    },
]

_DOCUMENTS = {
    "DOC-101": {
        "title": "2026 Q4 智能客服与 Agent 平台升级立项书",
        "points": [
            "目标：将传统关键词客服升级为 LangGraph 多工具协同 Agent，覆盖工单查询与制度检索。",
            "指标：工具调度准确率目标 >= 90%，缺参误调用拦截率 100%，P95 响应耗时控制在 2.5s 内。",
            "排期：第 1-2 周完成状态机与知识库联调，第 3 周灰度上线并接入 30 条基准集回归评测。",
        ],
    },
    "DOC-102": {
        "title": "研发周会纪要（支付与预约服务高并发治理）",
        "points": [
            "问题复盘：整点高并发请求同时读取余量导致重复写入风险，需补齐分布式锁与唯一索引兜底。",
            "技术改造：引入 Redis SET NX EX + Lua 原子解锁，并在无 Redis 环境下自动降级本地锁保证单测可跑。",
            "压测结论：本地 30 并发线程争抢同一时段零超卖，异常降级链路全部通过验证。",
        ],
    },
    "DOC-103": {
        "title": "新员工入职与开发环境配置手册",
        "points": [
            "账号开通：入职首日激活企业邮箱、Git 仓库权限及内部知识库访问权限。",
            "环境规范：Python 服务统一使用 3.10+ 虚拟环境，后端 Java 服务统一使用 JDK 17 + Spring Boot 3。",
            "安全要求：严禁将模型 API Key 硬编码进代码仓库，必须通过环境变量或密钥网关注入。",
        ],
    },
}

_TICKETS = {
    "TK-2001": {
        "title": "申请开通测试环境 MySQL 只读权限",
        "status": "已办结",
        "assignee": "DBA-陈工",
        "eta": "已完成授权",
    },
    "TK-2002": {
        "title": "企业 VPN 客户端证书过期续期处理",
        "status": "处理中",
        "assignee": "IT运维-林工",
        "eta": "预计今日 16:00 前完成",
    },
    "TK-2003": {
        "title": "11 月差旅住宿发票报销审批单",
        "status": "待部门主管审批",
        "assignee": "财务共享中心",
        "eta": "预计 2 个工作日内流转完毕",
    },
}

_SCHEDULES: list[dict[str, str]] = []


def search_kb(query: str, category: str = "") -> str:
    """Search the internal enterprise knowledge base for policies, SOPs, and guides.

    Args:
        query: Search keywords or question topic, e.g. "差旅报销发票" or "VPN连接".
        category: Optional category filter ("财务报销", "IT运维", "人事考勤", "研发流程").
    """
    q = query.strip().lower()
    cat = category.strip()
    scored: list[tuple[int, dict[str, Any]]] = []

    for item in _KNOWLEDGE_BASE:
        if cat and cat not in item["category"]:
            continue
        score = 0
        if q in item["title"].lower() or q in item["content"].lower():
            score += 3
        for kw in item["keywords"]:
            if kw in q or q in kw:
                score += 2
        if score > 0:
            scored.append((score, item))

    if not scored:
        categories = "、".join(sorted({it["category"] for it in _KNOWLEDGE_BASE}))
        return f"未检索到与“{query.strip()}”匹配的内部文档（当前收录分类：{categories}）。"

    scored.sort(key=lambda pair: pair[0], reverse=True)
    lines = []
    for _, item in scored[:2]:
        lines.append(
            f"[{item['id']} | {item['category']}] 《{item['title']}》：{item['content']}"
        )
    return "\n".join(lines)


def schedule_task(title: str, due_time: str, assignee: str = "本人") -> str:
    """Create an office schedule or task reminder.

    Args:
        title: Task or meeting title, e.g. "项目周会" or "提交报销单".
        due_time: Target reminder time in "YYYY-MM-DD HH:MM" format, e.g. "2026-12-12 15:00".
        assignee: Responsible person, defaults to "本人".
    """
    clean_title = title.strip()
    clean_time = due_time.strip()
    clean_assignee = assignee.strip() or "本人"
    task_id = f"SCH-{100 + len(_SCHEDULES) + 1}"
    record = {
        "id": task_id,
        "title": clean_title,
        "due_time": clean_time,
        "assignee": clean_assignee,
    }
    _SCHEDULES.append(record)
    return (
        f"已创建日程提醒 [{task_id}]：“{clean_title}”，"
        f"时间：{clean_time}，参与/负责人：{clean_assignee}。"
    )


def summarize_doc(doc_id: str, max_points: int = 3) -> str:
    """Generate a structured key-point summary for an internal document by ID.

    Args:
        doc_id: Document identifier such as "DOC-101", "DOC-102", or "DOC-103".
        max_points: Maximum bullet points to return (1-5, default 3).
    """
    norm_id = doc_id.strip().upper()
    doc = _DOCUMENTS.get(norm_id)
    if not doc:
        available = "、".join(sorted(_DOCUMENTS))
        return f"未找到编号为 '{norm_id}' 的文档，可查询文档编号：{available}。"
    limit = max(1, min(int(max_points), len(doc["points"])))
    bullets = "\n".join(
        f"{idx}. {pt}" for idx, pt in enumerate(doc["points"][:limit], start=1)
    )
    return f"《{doc['title']}》（{norm_id}）核心摘要：\n{bullets}"


def query_ticket(ticket_id: str) -> str:
    """Look up the status, assignee, and ETA of an enterprise IT/HR/approval ticket.

    Args:
        ticket_id: Ticket identifier, e.g. "TK-2001", "TK-2002", or "TK-2003".
    """
    norm_id = ticket_id.strip().upper()
    ticket = _TICKETS.get(norm_id)
    if not ticket:
        return f"未查到工单 '{norm_id}'，请核对工单编号（示例：TK-2001）。"
    return (
        f"工单 {norm_id}（{ticket['title']}）— 当前状态：{ticket['status']}，"
        f"处理人：{ticket['assignee']}，进展：{ticket['eta']}。"
    )


def _is_placeholder(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    if not text:
        return True
    return text.lower() in _PLACEHOLDER_VALUES or (
        text.startswith("<") and text.endswith(">")
    )


def _is_valid_due_time(text: str) -> bool:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            continue
    return False


def validate_tool_calls(tool_calls: list[dict[str, Any]]) -> str:
    """Validate pending tool calls before execution.

    Returns an empty string when all arguments are valid, or a clarification
    question when required parameters are missing, placeholder-fabricated, or malformed.
    """
    for call in tool_calls:
        name = call.get("name", "")
        args = call.get("args") or {}

        if name == "search_kb":
            query = args.get("query")
            if _is_placeholder(query) or len(str(query).strip()) < 2:
                return "请问您需要检索哪方面的内部制度或文档关键词？（如：差旅报销、VPN连接、年假考勤、上线SOP）"

        elif name == "schedule_task":
            title = args.get("title")
            due_time = args.get("due_time")
            if _is_placeholder(title):
                return "请提供需要创建的日程或提醒事项主题（例如：项目周会、提交报销单）。"
            if _is_placeholder(due_time) or not _is_valid_due_time(str(due_time).strip()):
                return "请提供准确的日程提醒时间（格式：YYYY-MM-DD HH:MM，例如 2026-12-12 15:00）。"

        elif name == "summarize_doc":
            doc_id = args.get("doc_id")
            if _is_placeholder(doc_id) or not re.fullmatch(
                r"DOC-\d{3,}", str(doc_id).strip().upper()
            ):
                available = "、".join(sorted(_DOCUMENTS))
                return f"请提供需要生成摘要的文档编号（例如：{available}）。"

        elif name == "query_ticket":
            ticket_id = args.get("ticket_id")
            if _is_placeholder(ticket_id) or not re.fullmatch(
                r"TK-\d{4,}", str(ticket_id).strip().upper()
            ):
                return "请提供需要查询的工单编号（格式如 TK-2001），我再为您查询处理进度。"

    return ""


def resolve_llm_config(env: dict[str, str] | None = None) -> tuple[str, str, str]:
    """Resolve (model, base_url, api_key) across OpenAI, Gemini, and DeepSeek APIs."""
    cfg = os.environ if env is None else env
    if cfg.get("LLM_API_KEY"):
        return (
            cfg.get("LLM_MODEL", "gpt-4o-mini"),
            cfg.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            cfg["LLM_API_KEY"],
        )
    if cfg.get("OPENAI_API_KEY"):
        return (
            cfg.get("LLM_MODEL", "gpt-4o-mini"),
            cfg.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            cfg["OPENAI_API_KEY"],
        )
    if cfg.get("GEMINI_API_KEY"):
        return (
            cfg.get("LLM_MODEL", "gemini-2.5-flash"),
            cfg.get(
                "LLM_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta/openai/",
            ),
            cfg["GEMINI_API_KEY"],
        )
    if cfg.get("DEEPSEEK_API_KEY"):
        return (
            cfg.get("LLM_MODEL", "deepseek-chat"),
            cfg.get("LLM_BASE_URL", "https://api.deepseek.com/v1"),
            cfg["DEEPSEEK_API_KEY"],
        )
    return ("", "", "")


def build_agent(llm: Any = None, checkpointer: Any = None):
    """Build the explicit LangGraph StateGraph with parameter validation & fallbacks."""
    from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.graph.message import add_messages

    AgentState = TypedDict(
        "AgentState",
        {
            "messages": Annotated[list[AnyMessage], add_messages],
            "missing_param_prompt": str,
            "tool_error_count": int,
        },
    )

    tools = [search_kb, schedule_task, summarize_doc, query_ticket]
    tool_map = {fn.__name__: fn for fn in tools}

    if llm is None:
        from langchain_openai import ChatOpenAI

        model_name, base_url, api_key = resolve_llm_config()
        llm = ChatOpenAI(
            model=model_name or "deepseek-chat",
            base_url=base_url or "https://api.deepseek.com/v1",
            api_key=api_key or None,
            temperature=0,
        )

    model_with_tools = llm.bind_tools(tools)

    system_prompt = (
        "你是企业办公多工具 AI 助手，负责协助员工完成内部文档检索（search_kb）、"
        "日程创建与提醒（schedule_task）、文档摘要（summarize_doc）及工单状态查询（query_ticket）。\n"
        "严格约束：\n"
        "1. 严禁脑补或编造用户未提供的必填参数（如工单号 ticket_id、文档号 doc_id、日程具体时间 YYYY-MM-DD HH:MM）。\n"
        "2. 当用户指令缺少必填参数时，直接礼貌反问用户补充信息，不要传入“未知”“待确认”等占位符。\n"
        "3. 回答简洁准确，引用内部制度时注明文档编号。"
    )

    def agent_node(state: dict[str, Any]) -> dict[str, Any]:
        messages = [SystemMessage(content=system_prompt), *state["messages"]]
        response = model_with_tools.invoke(messages)
        return {"messages": [response], "missing_param_prompt": ""}

    def validate_params_node(state: dict[str, Any]) -> dict[str, Any]:
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        prompt = validate_tool_calls(tool_calls)
        if not prompt:
            return {"missing_param_prompt": ""}

        cancelled_msgs = [
            ToolMessage(
                content=f"Validation blocked execution: {prompt}",
                tool_call_id=tc["id"],
                name=tc["name"],
            )
            for tc in tool_calls
        ]
        return {"messages": cancelled_msgs, "missing_param_prompt": prompt}

    def clarify_node(state: dict[str, Any]) -> dict[str, Any]:
        prompt = state.get("missing_param_prompt") or "请补充必要参数后重试。"
        return {
            "messages": [AIMessage(content=prompt)],
            "missing_param_prompt": "",
        }

    def tools_node(state: dict[str, Any]) -> dict[str, Any]:
        ai_msg = next(
            (m for m in reversed(state["messages"]) if getattr(m, "tool_calls", None)),
            None,
        )
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        results: list[ToolMessage] = []
        error_count = state.get("tool_error_count", 0)
        had_error = False

        for tc in tool_calls:
            name = tc["name"]
            fn = tool_map.get(name)
            if fn is None:
                had_error = True
                results.append(
                    ToolMessage(
                        content=f"Tool error: unknown tool '{name}'.",
                        tool_call_id=tc["id"],
                        name=name,
                    )
                )
                continue
            try:
                output = fn(**(tc.get("args") or {}))
                results.append(
                    ToolMessage(content=str(output), tool_call_id=tc["id"], name=name)
                )
            except Exception as exc:  # noqa: BLE001
                had_error = True
                results.append(
                    ToolMessage(
                        content=f"Tool execution failed ({type(exc).__name__}): {exc}",
                        tool_call_id=tc["id"],
                        name=name,
                    )
                )

        next_error_count = (error_count + 1) if had_error else 0
        return {"messages": results, "tool_error_count": next_error_count}

    def fallback_node(_state: dict[str, Any]) -> dict[str, Any]:
        return {
            "messages": [
                AIMessage(
                    content="抱歉，工具服务连续出现异常，已触发安全兜底中止执行，请稍后重试或联系 IT 服务台。"
                )
            ],
            "tool_error_count": 0,
        }

    def route_after_agent(state: dict[str, Any]) -> str:
        last_msg = state["messages"][-1]
        if getattr(last_msg, "tool_calls", None):
            return "validate_params"
        return END

    def route_after_validation(state: dict[str, Any]) -> str:
        if state.get("missing_param_prompt"):
            return "clarify"
        return "tools"

    def route_after_tools(state: dict[str, Any]) -> str:
        if state.get("tool_error_count", 0) >= MAX_TOOL_ERRORS:
            return "fallback"
        return "agent"

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("validate_params", validate_params_node)
    graph.add_node("clarify", clarify_node)
    graph.add_node("tools", tools_node)
    graph.add_node("fallback", fallback_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", route_after_agent, {"validate_params": "validate_params", END: END}
    )
    graph.add_conditional_edges(
        "validate_params",
        route_after_validation,
        {"clarify": "clarify", "tools": "tools"},
    )
    graph.add_conditional_edges(
        "tools", route_after_tools, {"fallback": "fallback", "agent": "agent"}
    )
    graph.add_edge("clarify", END)
    graph.add_edge("fallback", END)

    return graph.compile(checkpointer=checkpointer or MemorySaver())


def invoke_agent(
    agent: Any,
    user_input: str,
    thread_id: str = "office-session-1",
    recursion_limit: int = DEFAULT_RECURSION_LIMIT,
) -> str:
    """Invoke the compiled office agent with recursion_limit and exception fallbacks."""
    from langchain_core.messages import HumanMessage
    from langgraph.errors import GraphRecursionError

    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit,
    }
    try:
        result = agent.invoke(
            {
                "messages": [HumanMessage(content=user_input)],
                "missing_param_prompt": "",
                "tool_error_count": 0,
            },
            config=config,
        )
        return str(result["messages"][-1].content)
    except GraphRecursionError:
        return "抱歉，本次任务推理步数已达上限（recursion_limit），请拆分为更具体的指令重试。"
    except Exception as exc:  # noqa: BLE001
        return f"抱歉，办公助手服务暂时出现异常（{type(exc).__name__}），请稍后重试。"


def _selftest_langgraph_state_machine() -> list[tuple[str, bool]]:
    """Verify real LangGraph StateGraph branches with deterministic scripted LLM turns."""
    try:
        from langchain_core.messages import AIMessage
    except ImportError:
        return []

    class _ScriptedLLM:
        def __init__(self, responses: list[AIMessage]) -> None:
            self._responses = list(responses)
            self.calls = 0

        def bind_tools(self, _tools: list[Any]) -> "_ScriptedLLM":
            return self

        def invoke(self, _messages: list[Any]) -> AIMessage:
            idx = min(self.calls, len(self._responses) - 1)
            self.calls += 1
            return self._responses[idx]

    checks: list[tuple[str, bool]] = []

    # 1. Missing ticket_id placeholder must route to clarify without calling query_ticket.
    clarify_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc-1", "name": "query_ticket", "args": {"ticket_id": "待确认"}}
                ],
            ),
            AIMessage(content="SHOULD_NOT_BE_REACHED"),
        ]
    )
    agent1 = build_agent(llm=clarify_llm)
    reply1 = invoke_agent(agent1, "帮我查一下工单进度")
    checks.append(
        (
            "StateGraph routes fabricated/missing ticket_id to clarify branch",
            "工单编号" in reply1 and clarify_llm.calls == 1,
        )
    )

    # 2. Valid search_kb tool call flows through validate_params -> tools -> agent.
    valid_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc-2", "name": "search_kb", "args": {"query": "差旅报销"}}
                ],
            ),
            AIMessage(content="根据 [KB-01]，差旅报销需在返程后 15 个工作日内提交。"),
        ]
    )
    agent2 = build_agent(llm=valid_llm)
    reply2 = invoke_agent(agent2, "差旅报销有什么规定？")
    checks.append(
        (
            "StateGraph executes valid search_kb call and returns cited answer",
            "KB-01" in reply2 and valid_llm.calls == 2,
        )
    )

    # 3. Multi-turn follow-up after clarification remembers thread state via MemorySaver.
    multi_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "tc-3a",
                        "name": "schedule_task",
                        "args": {"title": "需求评审会", "due_time": "明天下午"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "tc-3b",
                        "name": "schedule_task",
                        "args": {"title": "需求评审会", "due_time": "2026-12-12 15:00"},
                    }
                ],
            ),
            AIMessage(content="已为您创建 2026-12-12 15:00 的“需求评审会”日程提醒。"),
        ]
    )
    agent3 = build_agent(llm=multi_llm)
    first_turn = invoke_agent(agent3, "帮我定个明天下午的需求评审会", thread_id="t-multi")
    second_turn = invoke_agent(agent3, "时间是 2026-12-12 15:00", thread_id="t-multi")
    checks.append(
        (
            "Multi-turn state flow intercepts malformed time then succeeds on follow-up",
            "YYYY-MM-DD" in first_turn and "需求评审会" in second_turn,
        )
    )

    # 4. Infinite tool loop hits recursion_limit fallback cleanly.
    loop_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc-loop", "name": "search_kb", "args": {"query": "报销"}}
                ],
            )
        ]
    )
    agent4 = build_agent(llm=loop_llm)
    reply4 = invoke_agent(agent4, "一直查报销", recursion_limit=4)
    checks.append(
        (
            "StateGraph enforces recursion_limit fallback",
            "recursion_limit" in reply4,
        )
    )

    return checks


def run_benchmark_check() -> list[tuple[str, bool]]:
    """Validate the 30-case office instruction benchmark schema and routing coverage."""
    if not BENCHMARK_FILE.exists():
        return [("30-case office benchmark file exists", False)]

    cases = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    expected_tools = {c.get("expected_tool") for c in cases}
    required = {"search_kb", "schedule_task", "summarize_doc", "query_ticket", "clarify"}
    return [
        ("30-case office benchmark contains 30 scenarios", len(cases) == 30),
        (
            "benchmark covers all 4 office tools plus missing-param clarify cases",
            required.issubset(expected_tools),
        ),
    ]


def selftest() -> int:
    """Verify all 4 office tools, parameter validator, 30-case dataset, and StateGraph."""
    _SCHEDULES.clear()
    checks: list[tuple[str, bool]] = []

    # 1. search_kb checks
    kb_reimburse = search_kb("差旅报销发票")
    checks.append(("search_kb hits reimbursement policy KB-01", "KB-01" in kb_reimburse))
    checks.append(("search_kb hits VPN guide KB-02", "KB-02" in search_kb("VPN远程连接")))
    checks.append(("search_kb hits leave policy KB-03", "KB-03" in search_kb("年假弹性打卡")))
    checks.append(("search_kb hits release SOP KB-04", "KB-04" in search_kb("生产上线发布")))
    checks.append(
        ("search_kb reports cleanly when no document matches", "未检索到" in search_kb("食堂菜谱"))
    )

    # 2. schedule_task checks
    sch = schedule_task("项目周会", "2026-12-12 15:00", "研发组")
    checks.append(("schedule_task assigns schedule ID", "SCH-101" in sch))
    checks.append(("schedule_task echoes title and due_time", "项目周会" in sch and "2026-12-12 15:00" in sch))

    # 3. summarize_doc checks
    doc_sum = summarize_doc("doc-101", max_points=2)
    checks.append(("summarize_doc normalizes lowercase ID", "DOC-101" in doc_sum))
    checks.append(("summarize_doc respects max_points limit", "1." in doc_sum and "2." in doc_sum and "3." not in doc_sum))
    checks.append(("summarize_doc handles unknown doc ID", "未找到编号" in summarize_doc("DOC-999")))

    # 4. query_ticket checks
    tk = query_ticket("  tk-2002 ")
    checks.append(("query_ticket normalizes whitespace and case", "TK-2002" in tk and "处理中" in tk))
    checks.append(("query_ticket handles unknown ticket ID", "未查到工单" in query_ticket("TK-9999")))

    # 5. Parameter validator checks
    checks.append(
        (
            "validator blocks placeholder query in search_kb",
            "关键词" in validate_tool_calls([{"name": "search_kb", "args": {"query": "待确认"}}]),
        )
    )
    checks.append(
        (
            "validator blocks non-ISO time in schedule_task",
            "YYYY-MM-DD"
            in validate_tool_calls(
                [{"name": "schedule_task", "args": {"title": "周会", "due_time": "明天下午三点"}}]
            ),
        )
    )
    checks.append(
        (
            "validator blocks missing doc_id in summarize_doc",
            "DOC-"
            in validate_tool_calls([{"name": "summarize_doc", "args": {"doc_id": "内部文档"}}]),
        )
    )
    checks.append(
        (
            "validator blocks missing ticket_id in query_ticket",
            "TK-"
            in validate_tool_calls([{"name": "query_ticket", "args": {"ticket_id": ""}}]),
        )
    )
    checks.append(
        (
            "validator passes valid arguments for all 4 tools",
            validate_tool_calls(
                [
                    {"name": "search_kb", "args": {"query": "差旅报销"}},
                    {"name": "schedule_task", "args": {"title": "周会", "due_time": "2026-12-12 15:00"}},
                    {"name": "summarize_doc", "args": {"doc_id": "DOC-101"}},
                    {"name": "query_ticket", "args": {"ticket_id": "TK-2001"}},
                ]
            )
            == "",
        )
    )

    checks.append(
        (
            "multi-model config resolves OpenAI, Gemini, and DeepSeek endpoints",
            resolve_llm_config({"OPENAI_API_KEY": "k1"})[0] == "gpt-4o-mini"
            and "generativelanguage.googleapis.com"
            in resolve_llm_config({"GEMINI_API_KEY": "k2"})[1]
            and resolve_llm_config({"DEEPSEEK_API_KEY": "k3"})[0] == "deepseek-chat",
        )
    )
    checks.extend(run_benchmark_check())
    checks.extend(_selftest_langgraph_state_machine())

    for label, passed in checks:
        print(f"  [{'ok' if passed else 'FAIL'}] {label}")
    failures = sum(1 for _, passed in checks if not passed)
    if failures:
        print(f"\nselftest FAILED: {failures} of {len(checks)}")
        return 1
    print(f"\nselftest passed: {len(checks)} checks, no API key required.")
    return 0


def run_live_eval() -> int:
    """Evaluate tool-calling accuracy across the 30-case enterprise office dataset."""
    from dotenv import load_dotenv

    load_dotenv()
    if not resolve_llm_config()[2]:
        print("No LLM API key set; running offline benchmark validation instead.")
        return selftest()

    from langchain_core.messages import HumanMessage

    cases = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    agent = build_agent()
    correct = 0

    for idx, case in enumerate(cases, start=1):
        thread_id = f"eval-case-{idx}"
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": DEFAULT_RECURSION_LIMIT}
        result = agent.invoke(
            {
                "messages": [HumanMessage(content=case["prompt"])],
                "missing_param_prompt": "",
                "tool_error_count": 0,
            },
            config=config,
        )
        tool_msgs = [
            m for m in result["messages"] if getattr(m, "type", "") == "tool"
        ]
        called_valid_tool = next(
            (
                m.name
                for m in tool_msgs
                if not str(m.content).startswith("Validation blocked")
            ),
            "clarify",
        )
        matched = called_valid_tool == case["expected_tool"]
        correct += int(matched)
        status = "PASS" if matched else "MISS"
        print(
            f"[{idx:02d}/30] {status} | expected={case['expected_tool']} actual={called_valid_tool} | {case['prompt']}"
        )

    acc = correct / len(cases) * 100
    print(f"\nBenchmark finished: {correct}/{len(cases)} ({acc:.1f}% accuracy)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Enterprise Office Multi-Tool AI Agent built on LangGraph StateGraph."
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="Verify tools, parameter validation, 30-case dataset & StateGraph offline.",
    )
    parser.add_argument(
        "--eval",
        action="store_true",
        help="Run the 30-case enterprise office benchmark suite.",
    )
    args = parser.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.eval:
        sys.exit(run_live_eval())

    from dotenv import load_dotenv

    load_dotenv()
    model_name, _, api_key = resolve_llm_config()
    if not api_key:
        raise SystemExit(
            "Please set OPENAI_API_KEY, GEMINI_API_KEY, DEEPSEEK_API_KEY, or LLM_API_KEY."
        )

    agent = build_agent()
    print(f"=== 多工具企业办公 AI Agent 助手 (LangGraph + {model_name}) ===")
    print("输入 'quit' 退出。可测试：内部文档检索、日程创建、文档摘要（DOC-101~103）、工单查询（TK-2001~2003）。\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit", "q"}:
            print("Agent: 再见，祝工作顺利！")
            break
        if not user_input:
            continue
        reply = invoke_agent(agent, user_input)
        print(f"Agent: {reply}\n")


if __name__ == "__main__":
    main()
