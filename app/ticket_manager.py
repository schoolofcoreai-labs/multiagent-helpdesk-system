from __future__ import annotations

from datetime import datetime
from pymongo import MongoClient


class TicketManager:
    def __init__(self, mongo_uri: str, db_name: str) -> None:
        self.client = MongoClient(mongo_uri)
        self.db = self.client[db_name]
        self.tickets = self.db["tickets"]
        self.tickets.create_index([("ticket_id", 1)], unique=True)

    def create_ticket(self, ticket_id: str, user_id: str, department: str = "UNKNOWN") -> None:
        self.tickets.update_one(
            {"ticket_id": ticket_id},
            {
                "$setOnInsert": {
                    "ticket_id": ticket_id,
                    "user_id": user_id,
                    "department": department,
                    "status": "open",
                    "created_at": datetime.utcnow(),
                },
                "$set": {
                    "updated_at": datetime.utcnow(),
                },
            },
            upsert=True,
        )

    def update_ticket_department(self, ticket_id: str, department: str) -> None:
        self.tickets.update_one(
            {"ticket_id": ticket_id},
            {
                "$set": {
                    "department": department,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

    def update_ticket_status(self, ticket_id: str, status: str) -> None:
        self.tickets.update_one(
            {"ticket_id": ticket_id},
            {
                "$set": {
                    "status": status,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

    def get_ticket(self, ticket_id: str):
        return self.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})