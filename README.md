# Multiagent Helpdesk System

A LangGraph-based multiagent internal helpdesk assistant that routes user conversations to specialized department agents — IT, HR, Admin, and General — with persistent MongoDB memory and ticket management.

---

## How It Works

A **Supervisor Agent** reads every user message and decides which department agent should respond. The selected agent uses long-term user memory, ticket history, and the current conversation to generate a context-aware reply. Everything is persisted to MongoDB per ticket.

```
User Message
     │
     ▼
Supervisor Agent  ──────────────────────────────────┐
     │                                              │
     ├──► IT Agent     (hardware, software, access) │
     ├──► HR Agent     (leave, payroll, benefits)   │  MongoDB
     ├──► Admin Agent  (rooms, passes, facilities)  │  Memory
     └──► General Agent (history, greetings, Q&A)  │
                                                    │
     Response ◄──────────────────────────────────────┘
```

---

## Agents

| Agent | Handles |
|---|---|
| **Supervisor** | Reads message + recent context, routes to the right department |
| **IT** | Laptop/desktop issues, login, VPN, email, software, printers, network |
| **HR** | Leave, attendance, payroll, onboarding, benefits, hiring, HR policy |
| **Admin** | Meeting rooms, visitor passes, access cards, stationery, transport, facilities |
| **General** | Greetings, conversation history questions, cross-session summaries |

---

## Tech Stack

- **[LangGraph](https://github.com/langchain-ai/langgraph)** — Agent graph orchestration
- **[LangChain Ollama](https://github.com/langchain-ai/langchain)** — Local LLM integration
- **[Ollama](https://ollama.com)** — Local model runtime (default: `qwen3:4b`)
- **MongoDB** — Persistent memory for users, tickets, and transcripts
- **Python** — Runtime

---

## Project Structure

```
supervisor_org_agent/
├── app/
│   ├── graph.py            # LangGraph agent graph, nodes, routing logic
│   ├── run.py              # CLI entry point — ticket creation, conversation loop
│   ├── mongo_memory.py     # User memory, ticket summaries, transcript storage
│   ├── ticket_manager.py   # Ticket CRUD and status tracking
│   └── prompts/
│       ├── supervisor.txt  # Routing instructions for the supervisor agent
│       ├── it.txt          # IT agent behavior and scope
│       ├── hr.txt          # HR agent behavior and scope
│       ├── admin.txt       # Admin agent behavior and scope
│       └── general.txt     # General agent behavior and scope
└── .env                    # Environment configuration
```

---

## Prerequisites

- Python 3.8+
- MongoDB running locally (default: `mongodb://localhost:27017`)
- Ollama installed and running with a model pulled

```bash
ollama pull qwen3:4b
```

---

## Setup

```bash
# 1. Clone the repo
git clone https://github.com/scai-learning-hub/multiagent-helpdesk-system.git
cd multiagent-helpdesk-system

# 2. Create and activate virtual environment
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

# 3. Install dependencies
pip install langchain langgraph langchain-ollama langchain-core pymongo python-dotenv

# 4. Configure environment
# Edit .env with your values (see Environment section below)

# 5. Run
cd app
python run.py
```

---

## Environment Variables

```env
MONGO_URI=mongodb://localhost:27017
MONGO_DB=org_supervisor_memory
OLLAMA_MODEL=qwen3:4b
```

---

## Running the System

```bash
cd app
python run.py
```

```
Enter user id: john_doe
Enter ticket id (optional, press Enter for new):

Using ticket id: TKT-20260406-143022-A1B2C3
LangGraph thread id: TKT-20260406-143022-A1B2C3
Type 'exit' to quit.
Type '/close' to save a summary and stop.

You: My VPN stopped working after I reinstalled Windows
Assistant: [IT Agent]
This is likely a VPN client configuration issue after the reinstall.

Try these steps:
- Reinstall the VPN client from the software portal
- Import your previous VPN profile or request a new config from IT
- Check that your credentials haven't expired

Let me know if you see any specific error message during connection.

You: I get "authentication failed"
Assistant: [IT Agent]
Authentication failure after a Windows reinstall is usually an expired credential or a missing certificate.

- Confirm your domain account password hasn't expired
- Try connecting using your full domain username: domain\username
- If you use certificate-based auth, request a new cert from IT

If none of these work, this likely needs a helpdesk reset on your VPN credentials.
```

### Reopening an Existing Ticket

```
Enter user id: john_doe
Enter ticket id (optional, press Enter for new): TKT-20260406-143022-A1B2C3

Loaded 4 historical messages from Mongo.

You: Same issue is back again
Assistant: [IT Agent]
...continues naturally from previous context...
```

### Closing a Ticket

```
You: /close
Do you want to save a ticket summary to long-term memory? (y/n)
> y
Issue summary: VPN authentication failure after Windows reinstall
Resolution status: resolved
Save device fact? (example: Dell Latitude 5440) leave blank to skip: Dell Latitude 5440
Save any reusable note? leave blank to skip:

Ticket summary saved.
Ticket closed.
```

---

## Memory System

All memory is stored in MongoDB under the configured database.

### Collections

| Collection | Purpose |
|---|---|
| `tickets` | Ticket metadata — status, department, timestamps |
| `ticket_messages` | Full conversation transcript per ticket |
| `ticket_summaries` | Saved summaries and reusable facts after `/close` |
| `user_memories` | Long-term user facts extracted from conversations |

### Automatic Fact Extraction

The system automatically detects and stores user facts from natural conversation:

| Phrase Detected | Stored Key |
|---|---|
| `"my employee id is ..."` | `employee_id` |
| `"my department is ..."` | `department` |
| `"my location is ..."` | `location` |
| `"my laptop model is ..."` | `laptop_model` |
| `"i work from ..."` | `work_mode_or_location` |

These facts are injected into every subsequent agent response for that user.

---

## Routing Logic

The Supervisor uses both the **latest message** and the **last 10 conversation turns** to decide routing.

### Smart Department Continuity

If the current conversation is already in a department (IT, HR, Admin), follow-up messages that start with markers like `"still"`, `"now"`, `"yes"`, `"no "`, `"same issue"`, `"it was"`, etc. are kept in the same department without re-routing.

General memory questions (`"what did I ask"`, `"summarize this"`, `"what are we discussing"`) always route to **GENERAL** regardless of current department.

---

## Ticket ID Format

```
TKT-YYYYMMDD-HHMMSS-XXXXXX
```

Example: `TKT-20260406-143022-A1B2C3`

---

## MongoDB Indexes

Created automatically on startup:

```
user_memories:      (user_id, key)     — unique
ticket_summaries:   (ticket_id)        — unique
ticket_messages:    (ticket_id, created_at)
tickets:            (ticket_id)        — unique
```

---

## Ticket Status Values

| Status | Meaning |
|---|---|
| `open` | Ticket created |
| `closed` | Closed via `/close` command |

Department is updated automatically when the Supervisor routes to IT, HR, or Admin.

---

## Supported Models

Any model available in your local Ollama install. Tested with:

- `qwen3:4b` (default — fast)
- `llama3.1:8b` (higher quality)
- `mistral:7b` (alternative)

Change the model in `.env`:

```env
OLLAMA_MODEL=llama3.1:8b
```
