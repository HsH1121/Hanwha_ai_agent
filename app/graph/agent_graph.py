# app/graph/agent_graph.py — 에이전트 루프를 LangGraph 그래프로 만든다 (STEP 06 1장)
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from app.config import MEMORY_KEEP_TURNS
from app.prompts import load_prompt
from app.schemas import ChatAnswer


class AgentState(TypedDict):
    """그래프가 노드 사이에서 주고받는 상태"""

    messages: Annotated[list[AnyMessage], add_messages]  # 대화 · 도구 기록. 노드가 돌려준 메시지는 뒤에 붙는다
    answer: dict | None  # 마지막 답. ChatAnswer를 dict로 바꿔 둔다 (체크포인터에 저장하기 쉽게)
    summary: str  # 오래된 대화의 요약 (3장)


def build_agent_graph(model, tools: list[BaseTool], system_prompt: str, checkpointer=None, summarizer=None):
    """model → (tools | answer) 그래프를 만든다. summarizer를 주면 긴 대화를 요약한다(3장)."""
    llm = model.bind_tools([*tools, ChatAnswer], tool_choice="any")  # STEP 05 3장과 같다: 답도 '답하기 도구'로 받는다

    # ── 노드 ────────────────────────────────────────────────
    async def call_model(state: AgentState) -> dict:
        """① 판단: 대화를 보고 다음에 할 일(도구 또는 답)을 고른다."""
        system = system_prompt
        if state.get("summary"):  # 요약이 있으면 지시문 뒤에 붙인다
            system += f"\n\n# 앞 대화 요약\n{state['summary']}"
        ai = await llm.ainvoke([SystemMessage(system), *state["messages"]])
        return {"messages": [ai]}

    async def summarize(state: AgentState) -> dict:
        """③ 긴 대화 줄이기: 최근 MEMORY_KEEP_TURNS번의 대화만 남기고 나머지는 요약으로 바꾼다."""
        old = _old_messages(state["messages"])
        lines = [f"이전 요약: {state['summary']}"] if state.get("summary") else []
        lines += [_line(m) for m in old if _line(m)]
        result = await summarizer.ainvoke([SystemMessage(load_prompt("summarize")), HumanMessage("\n".join(lines))])
        return {"summary": result.text, "messages": [RemoveMessage(id=m.id) for m in old]}

    def answer(state: AgentState) -> dict:
        """답하기 도구(ChatAnswer)의 인자를 꺼내 답으로 만든다."""
        ai: AIMessage = state["messages"][-1]
        done = [ToolMessage("답을 전달했다", tool_call_id=c["id"]) for c in ai.tool_calls]  # 짝 없는 도구 호출을 남기지 않는다
        for c in ai.tool_calls:
            if c["name"] == "ChatAnswer":
                return {"answer": ChatAnswer(**c["args"]).model_dump(), "messages": done}  # 모양 검사 후 dict로
        return {"answer": ChatAnswer(answer=ai.text, category="기타", found_in_rules=False, sources=[]).model_dump(), "messages": done}

    # ── 갈림길 ──────────────────────────────────────────────
    def route_start(state: AgentState) -> str:
        return "summarize" if summarizer and _old_messages(state["messages"]) else "model"

    def route_after_model(state: AgentState) -> str:
        ai: AIMessage = state["messages"][-1]
        names = [c["name"] for c in ai.tool_calls]
        if not names or "ChatAnswer" in names:
            return "answer"
        return "tools"

    # ── 조립 ────────────────────────────────────────────────
    graph = StateGraph(AgentState)
    graph.add_node("summarize", summarize)
    graph.add_node("model", call_model)
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=True))  # ② 행동 → ③ 관찰. 도구 오류도 글로 돌려준다
    graph.add_node("answer", answer)
    graph.add_conditional_edges(START, route_start, ["summarize", "model"])  # 대화가 길면 요약부터 한다 (3장)
    graph.add_edge("summarize", "model")
    graph.add_conditional_edges("model", route_after_model, ["tools", "answer"])
    graph.add_edge("tools", "model")
    graph.add_edge("answer", END)
    return graph.compile(checkpointer=checkpointer)


def _old_messages(messages: list[AnyMessage]) -> list[AnyMessage]:
    """최근 MEMORY_KEEP_TURNS번의 질문보다 앞에 있는 메시지. 질문(HumanMessage) 단위로 잘라 도구 호출과 결과가 갈라지지 않게 한다."""
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    if len(starts) <= MEMORY_KEEP_TURNS:
        return []
    return messages[: starts[-MEMORY_KEEP_TURNS]]


def _line(m: AnyMessage) -> str:
    """요약할 대화 한 줄. 질문과 최종 답만 남기고 도구 기록은 뺀다."""
    if isinstance(m, HumanMessage):
        return f"직원: {m.text}"
    if isinstance(m, AIMessage):
        for c in m.tool_calls:
            if c["name"] == "ChatAnswer":
                return f"도우미: {c['args'].get('answer', '')}"
    return ""
