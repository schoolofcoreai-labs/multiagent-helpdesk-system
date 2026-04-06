from __future__ import annotations

import uuid
from datetime import datetime

from dotenv import load_dotenv

from langchain_core.messages import HumanMessage, AIMessage

from graph import graph, ticket_manager, memory_manager

load_dotenv()


def make_ticket_id(prefix: str = "TKT") -> str:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    rand = str(uuid.uuid4())[:6].upper()
    return f"{prefix}-{ts}-{rand}"


def save_ticket_summary_interactive(ticket_id: str, user_id: str, department: str) -> None:
    print("\nDo you want to save a ticket summary to long-term memory? (y/n)")
    choice = input("> ").strip().lower()

    if choice != "y":
        return

    issue_summary = input("Issue summary: ").strip() or "No summary provided"
    resolution_status = input("Resolution status: ").strip() or "open"

    reusable_facts = {}

    add_device = input(
        "Save device fact? (example: Dell Latitude 5440) leave blank to skip: "
    ).strip()
    if add_device:
        reusable_facts["device_type"] = add_device
        memory_manager.upsert_user_memory(user_id, "device_type", add_device)

    add_note = input("Save any reusable note? leave blank to skip: ").strip()
    if add_note:
        reusable_facts["note"] = add_note

    memory_manager.save_ticket_summary(
        ticket_id=ticket_id,
        user_id=user_id,
        department=department,
        issue_summary=issue_summary,
        resolution_status=resolution_status,
        reusable_facts=reusable_facts,
    )

    print("\nTicket summary saved.\n")


def load_existing_ticket_context(ticket_id: str):
    """
    Load persisted transcript from Mongo when reopening an old ticket.
    """
    docs = memory_manager.get_ticket_messages(ticket_id, limit=20)
    messages = []

    for d in docs:
        role = d.get("role")
        content = d.get("content", "")
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))

    return messages


def main() -> None:
    user_id = input("Enter user id: ").strip() or "default_user"

    ticket_id = input("Enter ticket id (optional, press Enter for new): ").strip()
    is_existing_ticket = bool(ticket_id)

    if not ticket_id:
        ticket_id = make_ticket_id()

    thread_id = ticket_id

    ticket_manager.create_ticket(ticket_id=ticket_id, user_id=user_id)

    print(f"\nUsing ticket id: {ticket_id}")
    print(f"LangGraph thread id: {thread_id}")
    print("Type 'exit' to quit.")
    print("Type '/close' to save a summary and stop.\n")

    current_department = "UNKNOWN"
    session_seed_messages = []

    if is_existing_ticket:
        session_seed_messages = load_existing_ticket_context(ticket_id)
        if session_seed_messages:
            print(f"Loaded {len(session_seed_messages)} historical messages from Mongo.\n")

    first_turn = True

    while True:
        try:
            user_input = input("You: ").strip()
        except EOFError:
            print("\nSession closed.\n")
            break

        if user_input.lower() == "exit":
            break

        if user_input.lower() == "/close":
            save_ticket_summary_interactive(ticket_id, user_id, current_department)
            ticket_manager.update_ticket_status(ticket_id, "closed")
            print("Ticket closed.\n")
            break

        input_messages = [HumanMessage(content=user_input)]

        # On first turn of reopened ticket, hydrate graph with past transcript
        if first_turn and session_seed_messages:
            input_messages = session_seed_messages + input_messages

        result = graph.invoke(
            {
                "messages": input_messages,
                "next": "",
                "user_id": user_id,
                "ticket_id": ticket_id,
                "current_department": current_department,
            },
            config={"configurable": {"thread_id": thread_id}},
        )

        current_department = result.get("current_department", current_department)

        # Persist the new user turn
        memory_manager.add_ticket_message(
            ticket_id=ticket_id,
            user_id=user_id,
            role="user",
            content=user_input,
            department=current_department,
        )

        last_msg = result["messages"][-1]
        if isinstance(last_msg, AIMessage):
            print(f"\nAssistant: {last_msg.content}\n")

            # Persist assistant reply
            memory_manager.add_ticket_message(
                ticket_id=ticket_id,
                user_id=user_id,
                role="assistant",
                content=last_msg.content,
                department=current_department,
            )
        else:
            print("\nAssistant: No assistant response was generated.\n")

        first_turn = False


if __name__ == "__main__":
    main()