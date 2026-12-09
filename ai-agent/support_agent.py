"""
Multi-Tool AI Agent Assistant (LangGraph StateGraph + DeepSeek API)

A tool-using ReAct agent built with an explicit LangGraph ``StateGraph``:
    agent -> validate_params -> (clarify | tools) -> (agent | fallback)

Core features:
- 4 backend tools: lookup_order, estimate_shipping, refund_policy, query_court
- Parameter validation node before tool execution to block hallucinated/missing params
- Explicit recursion_limit & tool exception fallback to prevent infinite loops
- Multi-turn state persistence via MemorySaver checkpointer

Run:
    export DEEPSEEK_API_KEY="sk-..."
    python support_agent.py
    python support_agent.py --selftest   # check tools & state graph, no API key needed
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import date, timedelta
from typing import Annotated, Any, TypedDict

SHIPPING_DAYS = 3
DEFAULT_RECURSION_LIMIT = 8
MAX_TOOL_ERRORS = 3

# Common placeholder strings models tend to fabricate when a user omits a required argument.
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
    "订单号",
    "场地",
    "球场",
    "某场地",
}

# --------------------------------------------------------------------------- #
# Mock backend data. Replace with database or REST API calls in production.
# --------------------------------------------------------------------------- #
_ORDERS = {
    "A1001": {"item": "无线耳机", "status": "shipped", "total": 79.99},
    "A1002": {"item": "机械键盘", "status": "processing", "total": 119.00},
    "A1003": {"item": "USB-C 集线器", "status": "delivered", "total": 34.50},
}


def lookup_order(order_id: str) -> str:
    """Look up the status and details of a customer order by its order ID.

    Args:
        order_id: The order identifier, e.g. "A1001".
    """
    order_id = order_id.strip().upper()
    order = _ORDERS.get(order_id)
    if not order:
        return f"No order found with ID '{order_id}'. Please double-check the ID."
    return (
        f"Order {order_id}: {order['item']} — status: {order['status']}, "
        f"total: ${order['total']:.2f}."
    )


def estimate_shipping(order_id: str) -> str:
    """Estimate the delivery date for an order that has shipped.

    Args:
        order_id: The order identifier, e.g. "A1001".
    """
    order_id = order_id.strip().upper()
    order = _ORDERS.get(order_id)
    if not order:
        return f"No order found with ID '{order_id}'."
    if order["status"] == "delivered":
        return f"Order {order_id} has already been delivered."
    if order["status"] == "processing":
        return f"Order {order_id} is still processing and has not shipped yet."
    eta = date.today() + timedelta(days=SHIPPING_DAYS)
    return f"Order {order_id} should arrive around {eta.isoformat()}."


def refund_policy() -> str:
    """Return the store's refund and return policy."""
    return (
        "Refunds are available within 30 days of delivery for unused items in "
        "their original packaging. Refunds are processed to the original payment "
        "method within 5-7 business days after we receive the returned item."
    )


# --------------------------------------------------------------------------- #
# Campus sports courts (mocked in-memory, same idea as _ORDERS above).
# --------------------------------------------------------------------------- #
_COURTS = {
    "羽毛球": {
        "unit": "片",
        "total": 8,
        "available": 3,
        "slots": ["18:00-19:00", "19:00-20:00", "20:00-21:00"],
    },
    "篮球": {"unit": "块", "total": 4, "available": 1, "slots": ["18:00-19:00"]},
    "网球": {"unit": "块", "total": 2, "available": 0, "slots": []},
    "乒乓球": {
        "unit": "张",
        "total": 12,
        "available": 7,
        "slots": ["18:00-19:00", "19:00-20:00"],
    },
}


def query_court(venue: str, day: str = "") -> str:
    """Check the remaining availability of a campus sports court.

    Args:
        venue: The court type, e.g. "羽毛球", "羽毛球场" or "羽毛球馆".
        day: The date to check in YYYY-MM-DD format, e.g. "2026-12-08". Defaults to today.
    """
    venue = venue.strip()
    for suffix in ("场地", "场馆", "场", "馆"):
        if venue.endswith(suffix) and len(venue) > len(suffix):
            venue = venue[: -len(suffix)]
            break
    court = _COURTS.get(venue)
    if court is None:
        supported = "、".join(_COURTS)
        return f"暂不支持查询“{venue}”，目前可查场地：{supported}。"
    if not day:
        day = date.today().isoformat()
    if court["available"] <= 0:
        return (
            f"{day} {venue}已约满（共 {court['total']}{court['unit']}，"
            f"剩余 0{court['unit']}）。"
        )
    slots = "、".join(court["slots"]) if court["slots"] else "无"
    return (
        f"{day} {venue}：共 {court['total']}{court['unit']}，"
        f"剩余 {court['available']}{court['unit']}，可约时段：{slots}。"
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


def validate_tool_calls(tool_calls: list[dict[str, Any]]) -> str:
    """Validate pending tool calls before execution.

    Returns an empty string when all tool arguments are valid, or a clear
    clarification prompt when required arguments are missing or fabricated.
    """
    for call in tool_calls:
        name = call.get("name", "")
        args = call.get("args") or {}

        if name in {"lookup_order", "estimate_shipping"}:
            order_id = args.get("order_id")
            if _is_placeholder(order_id):
                return "请先提供需要查询的订单编号（例如 A1001），我再为您核实订单或物流状态。"

        elif name == "query_court":
            venue = args.get("venue")
            day = args.get("day", "")
            if _is_placeholder(venue):
                supported = "、".join(_COURTS)
                return f"请问您想查询哪种体育场地？（目前支持：{supported}）"
            if day and not _is_placeholder(day):
                day_str = str(day).strip()
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_str):
                    return "请提供标准格式的预约日期（例如 2026-12-10），或留空以查询今天余量。"
                try:
                    date.fromisoformat(day_str)
                except ValueError:
                    return f"日期“{day_str}”无效，请提供正确的 YYYY-MM-DD 日期。"

    return ""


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

    tools = [lookup_order, estimate_shipping, refund_policy, query_court]
    tool_map = {fn.__name__: fn for fn in tools}

    if llm is None:
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model="deepseek-chat",
            base_url="https://api.deepseek.com/v1",
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            temperature=0,
        )

    model_with_tools = llm.bind_tools(tools)

    system_prompt = (
        "You are a helpful AI customer & campus service assistant. "
        "Use the available tools to answer questions about orders, shipping, refunds, "
        "and campus sports court availability (query_court). "
        "NEVER guess or fabricate missing parameters such as order_id or venue; "
        "ask the user to clarify when required information is missing. "
        "If you cannot help with something, apologize and suggest contacting support@example.com."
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

        # Pair skipped tool calls with ToolMessages to preserve valid message history.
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
        prompt = state.get("missing_param_prompt") or "请补充必要信息后重试。"
        return {
            "messages": [AIMessage(content=prompt)],
            "missing_param_prompt": "",
        }

    def tools_node(state: dict[str, Any]) -> dict[str, Any]:
        # Find the most recent AIMessage that issued tool_calls.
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
            except Exception as exc:  # noqa: BLE001 - intentional tool boundary fallback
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
                    content="抱歉，工具调用连续出现异常，已自动中止执行以保障系统稳定，请稍后重试或联系 support@example.com。"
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
    thread_id: str = "support-session-1",
    recursion_limit: int = DEFAULT_RECURSION_LIMIT,
) -> str:
    """Invoke the compiled agent with recursion_limit and exception fallbacks."""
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
        return "抱歉，本次对话推理步数已达上限（recursion_limit），请换一种更具体的描述重试。"
    except Exception as exc:  # noqa: BLE001 - top-level runtime fallback
        return f"抱歉，服务暂时出现异常（{type(exc).__name__}），请稍后重试。"


def _selftest_langgraph_state_machine() -> list[tuple[str, bool]]:
    """Run real LangGraph StateGraph checks with a deterministic fake LLM if installed."""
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

    # 1. Missing order_id must route to clarify without calling lookup_order.
    clarify_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "tc-1", "name": "lookup_order", "args": {"order_id": "未知"}}
                ],
            ),
            AIMessage(content="SHOULD_NOT_BE_REACHED"),
        ]
    )
    agent1 = build_agent(llm=clarify_llm)
    reply1 = invoke_agent(agent1, "帮我查一下订单")
    checks.append(
        (
            "StateGraph routes missing param to clarify branch",
            "订单编号" in reply1 and clarify_llm.calls == 1,
        )
    )

    # 2. Valid query_court call routes through validate_params -> tools -> agent.
    valid_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "tc-2",
                        "name": "query_court",
                        "args": {"venue": "羽毛球", "day": "2026-12-10"},
                    }
                ],
            ),
            AIMessage(content="2026-12-10 羽毛球还有 3 片空闲场地。"),
        ]
    )
    agent2 = build_agent(llm=valid_llm)
    reply2 = invoke_agent(agent2, "12月10号羽毛球还有场地吗")
    checks.append(
        (
            "StateGraph executes valid tool call and returns final answer",
            "3 片" in reply2 and valid_llm.calls == 2,
        )
    )

    # 3. Looping tool calls hit recursion_limit and return graceful fallback.
    loop_llm = _ScriptedLLM(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "tc-loop", "name": "refund_policy", "args": {}}],
            )
        ]
    )
    agent3 = build_agent(llm=loop_llm)
    reply3 = invoke_agent(agent3, "一直查退换政策", recursion_limit=4)
    checks.append(
        (
            "StateGraph enforces recursion_limit fallback",
            "recursion_limit" in reply3,
        )
    )

    return checks


def selftest() -> int:
    """Check every tool, parameter validator, and StateGraph branch without an API key."""
    checks: list[tuple[str, bool]] = []

    shipped = lookup_order("A1001")
    checks.append(("a known order is found", "无线耳机" in shipped))
    checks.append(("its status is reported", "shipped" in shipped))
    checks.append(("the price is formatted to two decimals", "$79.99" in shipped))
    checks.append(
        ("a whole-pound price keeps both decimals", "$119.00" in lookup_order("A1002"))
    )
    checks.append(("lookup is case-insensitive", lookup_order("a1001") == shipped))
    checks.append(
        ("surrounding whitespace is ignored", lookup_order("  A1001  ") == shipped)
    )

    missing = lookup_order("NOPE")
    checks.append(("an unknown order says so plainly", "No order found" in missing))
    checks.append(("and does not invent an item", "无线耳机" not in missing))

    eta = estimate_shipping("A1001")
    expected = (date.today() + timedelta(days=SHIPPING_DAYS)).isoformat()
    checks.append(("a shipped order gets a delivery estimate", expected in eta))
    checks.append(
        (
            "delivered orders are not given a future date",
            "already been delivered" in estimate_shipping("A1003"),
        )
    )
    checks.append(
        (
            "processing orders are not given a delivery date",
            "has not shipped yet" in estimate_shipping("A1002"),
        )
    )
    checks.append(
        (
            "shipping honours an unknown order too",
            "No order found" in estimate_shipping("NOPE"),
        )
    )

    policy = refund_policy()
    checks.append(("the refund window is stated", "30 days" in policy))
    checks.append(("and how long a refund takes", "5-7 business days" in policy))

    court = query_court("羽毛球")
    checks.append(("badminton courts report remaining availability", "剩余 3片" in court))
    checks.append(
        ("venue suffixes are tolerated", query_court("羽毛球场") == court)
    )
    checks.append(("a fully booked court says so", "已约满" in query_court("网球")))
    unknown = query_court("足球")
    checks.append(
        (
            "an unsupported venue says so and lists what is available",
            "暂不支持" in unknown and "羽毛球" in unknown,
        )
    )

    # Parameter validation checks (guard against hallucinated placeholders).
    checks.append(
        (
            "validator rejects empty or placeholder order_id",
            "订单编号"
            in validate_tool_calls(
                [{"name": "lookup_order", "args": {"order_id": "待确认"}}]
            ),
        )
    )
    checks.append(
        (
            "validator rejects vague court venue",
            "体育场地"
            in validate_tool_calls(
                [{"name": "query_court", "args": {"venue": "场地"}}]
            ),
        )
    )
    checks.append(
        (
            "validator rejects invalid date format",
            "YYYY-MM-DD"
            in validate_tool_calls(
                [
                    {
                        "name": "query_court",
                        "args": {"venue": "羽毛球", "day": "2026-02-30"},
                    }
                ]
            ),
        )
    )
    checks.append(
        (
            "validator accepts valid court & order arguments",
            validate_tool_calls(
                [
                    {"name": "lookup_order", "args": {"order_id": "A1001"}},
                    {
                        "name": "query_court",
                        "args": {"venue": "羽毛球", "day": "2026-12-10"},
                    },
                ]
            )
            == "",
        )
    )

    checks.extend(_selftest_langgraph_state_machine())

    for label, passed in checks:
        print(f"  [{'ok' if passed else 'FAIL'}] {label}")
    failures = sum(1 for _, passed in checks if not passed)
    if failures:
        print(f"\nselftest FAILED: {failures} of {len(checks)}")
        return 1
    print(f"\nselftest passed: {len(checks)} checks, no API key required.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Multi-tool AI Agent built on LangGraph StateGraph."
    )
    parser.add_argument(
        "--selftest", action="store_true", help="Check tools, validation & graph and exit."
    )
    if parser.parse_args().selftest:
        sys.exit(selftest())

    from dotenv import load_dotenv

    load_dotenv()
    if not os.getenv("DEEPSEEK_API_KEY"):
        raise SystemExit("Please set the DEEPSEEK_API_KEY environment variable.")

    agent = build_agent()

    print("=== Multi-Tool AI Agent (LangGraph StateGraph + DeepSeek) ===")
    print("Type 'quit' to exit.\n")
    print("Sample orders you can ask about: A1001, A1002, A1003")
    print(
        "You can also ask about campus court availability (羽毛球, 篮球, 网球, 乒乓球).\n"
    )

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in {"quit", "exit", "q"}:
            print("Agent: Thanks for stopping by. Have a great day!")
            break
        if not user_input:
            continue

        reply = invoke_agent(agent, user_input)
        print(f"Agent: {reply}\n")


if __name__ == "__main__":
    main()
