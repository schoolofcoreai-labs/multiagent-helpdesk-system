from __future__ import annotations

import os
from typing import Literal, TypedDict, List

from dotenv import load_dotenv
from typing_extensions import Annotated

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_ollama import ChatOllama

from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import InMemorySaver

from mongo_memory import MongoMemoryManager
from ticket_manager import TicketManager

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_prompt(relative_path: str) -> str:
    full_path = os.path.join(BASE_DIR, relative_path)
    with open(full_path, "r", encoding="utf-8") as f:
        return f.read().strip()


MODEL_NAME = os.getenv("OLLAMA_MODEL", "qwen3:4b")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "org_supervisor_memory")

llm = ChatOllama(model=MODEL_NAME, temperature=0)

memory_manager = MongoMemoryManager(MONGO_URI, MONGO_DB)
ticket_manager = TicketManager(MONGO_URI, MONGO_DB)

SUPERVISOR_PROMPT = load_prompt("prompts/supervisor.txt")
HR_PROMPT = load_prompt("prompts/hr.txt")
IT_PROMPT = load_prompt("prompts/it.txt")
ADMIN_PROMPT = load_prompt("prompts/admin.txt")
GENERAL_PROMPT = load_prompt("prompts/general.txt")


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    next: str
    user_id: str
    ticket_id: str
    current_department: str


def get_recent_messages(state: AgentState, limit: int = 10) -> List[BaseMessage]:
    return state.get("messages", [])[-limit:]


def get_last_user_message(state: AgentState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return msg.content
    return ""


def build_context_block(state: AgentState) -> str:
    lines = []
    for msg in get_recent_messages(state, limit=10):
        if isinstance(msg, HumanMessage):
            lines.append(f"User: {msg.content}")
        elif isinstance(msg, AIMessage):
            lines.append(f"Assistant: {msg.content}")
    return "\n".join(lines) if lines else "No recent conversation available."


def should_keep_current_department(state: AgentState) -> bool:
    current_dept = state.get("current_department", "UNKNOWN")
    if current_dept not in {"HR", "IT", "ADMIN"}:
        return False

    last_user = get_last_user_message(state).strip().lower()

    general_memory_questions = [
        "what was my first question",
        "what did i ask",
        "what we discussed",
        "what were we discussing",
        "summarize this",
        "what are we discussing",
        "what was my previous",
    ]
    if any(q in last_user for q in general_memory_questions):
        return False

    followup_markers = [
        "it was",
        "it is",
        "still",
        "now",
        "no ",
        "yes",
        "nope",
        "same issue",
        "continuing",
        "again",
        "this",
        "that",
        "yesterday",
        "today",
    ]

    return any(last_user.startswith(marker) for marker in followup_markers)


def supervisor_node(state: AgentState) -> dict:
    if should_keep_current_department(state):
        dept = state["current_department"]
        return {"next": dept, "current_department": dept}

    last_user_msg = get_last_user_message(state)
    context_block = build_context_block(state)

    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{SUPERVISOR_PROMPT}\n\n"
                    f"Recent conversation:\n{context_block}\n\n"
                    "Routing rule:\n"
                    "- Use both latest message and recent context.\n"
                    "- Keep same department for ambiguous follow-ups.\n"
                    "- Use GENERAL for conversation-memory questions."
                )
            ),
            HumanMessage(content=last_user_msg),
        ]
    )

    decision = response.content.strip().upper()
    if decision not in {"HR", "IT", "ADMIN", "GENERAL"}:
        decision = "GENERAL"

    if decision in {"HR", "IT", "ADMIN"}:
        ticket_manager.update_ticket_department(state["ticket_id"], decision)

    return {
        "next": decision,
        "current_department": decision if decision in {"HR", "IT", "ADMIN"} else state.get("current_department", "UNKNOWN"),
    }


def hr_node(state: AgentState) -> dict:
    user_id = state["user_id"]
    ticket_id = state["ticket_id"]
    last_user_msg = get_last_user_message(state)

    user_memories = memory_manager.format_user_memories(user_id)
    ticket_summary = memory_manager.format_ticket_summary(ticket_id)
    transcript = memory_manager.format_ticket_messages(ticket_id, limit=12)
    context_block = build_context_block(state)

    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{HR_PROMPT}\n\n"
                    f"User long-term memory:\n{user_memories}\n\n"
                    f"Existing ticket summary:\n{ticket_summary}\n\n"
                    f"Stored transcript:\n{transcript}\n\n"
                    f"Current in-memory conversation:\n{context_block}"
                )
            ),
            HumanMessage(content=last_user_msg),
        ]
    )

    memory_manager.save_simple_fact_if_relevant(user_id, last_user_msg)

    return {
        "messages": [AIMessage(content=f"[HR Agent]\n{response.content}")],
        "next": "GENERAL",
        "current_department": "HR",
    }


def it_node(state: AgentState) -> dict:
    user_id = state["user_id"]
    ticket_id = state["ticket_id"]
    last_user_msg = get_last_user_message(state)

    user_memories = memory_manager.format_user_memories(user_id)
    ticket_summary = memory_manager.format_ticket_summary(ticket_id)
    transcript = memory_manager.format_ticket_messages(ticket_id, limit=12)
    context_block = build_context_block(state)

    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{IT_PROMPT}\n\n"
                    f"User long-term memory:\n{user_memories}\n\n"
                    f"Existing ticket summary:\n{ticket_summary}\n\n"
                    f"Stored transcript:\n{transcript}\n\n"
                    f"Current in-memory conversation:\n{context_block}\n\n"
                    "Continue the same technical issue naturally."
                )
            ),
            HumanMessage(content=last_user_msg),
        ]
    )

    memory_manager.save_simple_fact_if_relevant(user_id, last_user_msg)

    return {
        "messages": [AIMessage(content=f"[IT Agent]\n{response.content}")],
        "next": "GENERAL",
        "current_department": "IT",
    }


def admin_node(state: AgentState) -> dict:
    user_id = state["user_id"]
    ticket_id = state["ticket_id"]
    last_user_msg = get_last_user_message(state)

    user_memories = memory_manager.format_user_memories(user_id)
    ticket_summary = memory_manager.format_ticket_summary(ticket_id)
    transcript = memory_manager.format_ticket_messages(ticket_id, limit=12)
    context_block = build_context_block(state)

    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{ADMIN_PROMPT}\n\n"
                    f"User long-term memory:\n{user_memories}\n\n"
                    f"Existing ticket summary:\n{ticket_summary}\n\n"
                    f"Stored transcript:\n{transcript}\n\n"
                    f"Current in-memory conversation:\n{context_block}"
                )
            ),
            HumanMessage(content=last_user_msg),
        ]
    )

    memory_manager.save_simple_fact_if_relevant(user_id, last_user_msg)

    return {
        "messages": [AIMessage(content=f"[ADMIN Agent]\n{response.content}")],
        "next": "GENERAL",
        "current_department": "ADMIN",
    }


def general_node(state: AgentState) -> dict:
    user_id = state["user_id"]
    ticket_id = state["ticket_id"]
    last_user_msg = get_last_user_message(state)

    user_memories = memory_manager.format_user_memories(user_id)
    ticket_summary = memory_manager.format_ticket_summary(ticket_id)
    transcript = memory_manager.format_ticket_messages(ticket_id, limit=20)
    context_block = build_context_block(state)

    response = llm.invoke(
        [
            SystemMessage(
                content=(
                    f"{GENERAL_PROMPT}\n\n"
                    f"User long-term memory:\n{user_memories}\n\n"
                    f"Existing ticket summary:\n{ticket_summary}\n\n"
                    f"Stored transcript:\n{transcript}\n\n"
                    f"Current in-memory conversation:\n{context_block}\n\n"
                    "When asked about earlier conversation, prefer the stored transcript if available."
                )
            ),
            HumanMessage(content=last_user_msg),
        ]
    )

    return {
        "messages": [AIMessage(content=f"[General Agent]\n{response.content}")],
        "next": "GENERAL",
        "current_department": state.get("current_department", "UNKNOWN"),
    }


def route_supervisor(state: AgentState) -> Literal["hr", "it", "admin", "general"]:
    if state["next"] == "HR":
        return "hr"
    if state["next"] == "IT":
        return "it"
    if state["next"] == "ADMIN":
        return "admin"
    return "general"


builder = StateGraph(AgentState)

builder.add_node("supervisor", supervisor_node)
builder.add_node("hr", hr_node)
builder.add_node("it", it_node)
builder.add_node("admin", admin_node)
builder.add_node("general", general_node)

builder.add_edge(START, "supervisor")
builder.add_conditional_edges("supervisor", route_supervisor)
builder.add_edge("hr", END)
builder.add_edge("it", END)
builder.add_edge("admin", END)
builder.add_edge("general", END)

checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer)