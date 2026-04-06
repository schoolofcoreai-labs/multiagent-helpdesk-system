from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from pymongo import MongoClient


class MongoMemoryManager:
    def __init__(self, mongo_uri: str, db_name: str) -> None:
        self.client = MongoClient(mongo_uri)
        self.db = self.client[db_name]

        self.user_memories = self.db["user_memories"]
        self.ticket_summaries = self.db["ticket_summaries"]
        self.ticket_messages = self.db["ticket_messages"]

        self.user_memories.create_index([("user_id", 1), ("key", 1)], unique=True)
        self.ticket_summaries.create_index([("ticket_id", 1)], unique=True)
        self.ticket_messages.create_index([("ticket_id", 1), ("created_at", 1)])

    # ---------- Long-term user memory ----------
    def upsert_user_memory(self, user_id: str, key: str, value: Any) -> None:
        self.user_memories.update_one(
            {"user_id": user_id, "key": key},
            {
                "$set": {
                    "value": value,
                    "updated_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )

    def get_user_memories(self, user_id: str) -> List[Dict[str, Any]]:
        return list(
            self.user_memories.find(
                {"user_id": user_id},
                {"_id": 0, "user_id": 0}
            )
        )

    def format_user_memories(self, user_id: str) -> str:
        memories = self.get_user_memories(user_id)
        if not memories:
            return "No long-term user memory available."

        lines = []
        for item in memories:
            lines.append(f"- {item['key']}: {item['value']}")
        return "\n".join(lines)

    # ---------- Ticket summaries ----------
    def save_ticket_summary(
        self,
        ticket_id: str,
        user_id: str,
        department: str,
        issue_summary: str,
        resolution_status: str,
        reusable_facts: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.ticket_summaries.update_one(
            {"ticket_id": ticket_id},
            {
                "$set": {
                    "user_id": user_id,
                    "department": department,
                    "issue_summary": issue_summary,
                    "resolution_status": resolution_status,
                    "reusable_facts": reusable_facts or {},
                    "updated_at": datetime.utcnow(),
                }
            },
            upsert=True,
        )

    def get_ticket_summary(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        return self.ticket_summaries.find_one(
            {"ticket_id": ticket_id},
            {"_id": 0}
        )

    def format_ticket_summary(self, ticket_id: str) -> str:
        summary = self.get_ticket_summary(ticket_id)
        if not summary:
            return "No ticket summary available."

        lines = [
            f"- department: {summary.get('department', 'unknown')}",
            f"- issue_summary: {summary.get('issue_summary', 'n/a')}",
            f"- resolution_status: {summary.get('resolution_status', 'n/a')}",
        ]

        reusable_facts = summary.get("reusable_facts", {})
        if reusable_facts:
            lines.append("- reusable_facts:")
            for k, v in reusable_facts.items():
                lines.append(f"  - {k}: {v}")

        return "\n".join(lines)

    # ---------- Ticket transcript storage ----------
    def add_ticket_message(
        self,
        ticket_id: str,
        user_id: str,
        role: str,
        content: str,
        department: Optional[str] = None,
    ) -> None:
        self.ticket_messages.insert_one(
            {
                "ticket_id": ticket_id,
                "user_id": user_id,
                "role": role,  # "user" or "assistant"
                "content": content,
                "department": department,
                "created_at": datetime.utcnow(),
            }
        )

    def get_ticket_messages(self, ticket_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        docs = list(
            self.ticket_messages.find(
                {"ticket_id": ticket_id},
                {"_id": 0}
            ).sort("created_at", 1)
        )
        if limit > 0:
            docs = docs[-limit:]
        return docs

    def format_ticket_messages(self, ticket_id: str, limit: int = 20) -> str:
        docs = self.get_ticket_messages(ticket_id, limit=limit)
        if not docs:
            return "No transcript available."

        lines = []
        for d in docs:
            role = d.get("role", "unknown").capitalize()
            content = d.get("content", "")
            lines.append(f"{role}: {content}")
        return "\n".join(lines)

    # ---------- Simple extraction rules ----------
    def save_simple_fact_if_relevant(self, user_id: str, text: str) -> None:
        lower_text = text.lower()

        if "employee id is" in lower_text:
            idx = lower_text.find("employee id is")
            value = text[idx + len("employee id is"):].strip()
            if value:
                self.upsert_user_memory(user_id, "employee_id", value)

        if "my department is" in lower_text:
            idx = lower_text.find("my department is")
            value = text[idx + len("my department is"):].strip()
            if value:
                self.upsert_user_memory(user_id, "department", value)

        if "my location is" in lower_text:
            idx = lower_text.find("my location is")
            value = text[idx + len("my location is"):].strip()
            if value:
                self.upsert_user_memory(user_id, "location", value)

        if "my laptop model is" in lower_text:
            idx = lower_text.find("my laptop model is")
            value = text[idx + len("my laptop model is"):].strip()
            if value:
                self.upsert_user_memory(user_id, "laptop_model", value)

        if "i work from" in lower_text:
            idx = lower_text.find("i work from")
            value = text[idx + len("i work from"):].strip()
            if value:
                self.upsert_user_memory(user_id, "work_mode_or_location", value)