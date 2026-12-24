# SupportFlow AI

[![Backend offline tests](https://github.com/mustaphy666/sup/actions/workflows/backend-ci.yml/badge.svg?branch=upgrade%2Fsecurity-foundation)](https://github.com/mustaphy666/sup/actions/workflows/backend-ci.yml?query=branch%3Aupgrade%2Fsecurity-foundation)

### Agentic Customer Support System powered by Gemini

SupportFlow AI is an end-to-end AI customer support platform that combines **LLM reasoning, function calling, RAG, conversation memory, and backend actions**.

Instead of simply generating chatbot responses, the agent can investigate customer accounts, retrieve transactions, search company policies, evaluate refund eligibility, create refund requests, and open support tickets.

---

## 🚀 Overview

Traditional customer-support chatbots mainly answer questions.

SupportFlow AI is designed to **reason and take action**.

A typical interaction looks like:

```text
Customer
   │
   ▼
SupportFlow AI Agent
   │
   ├── Understand request
   │
   ├── Search knowledge base
   │
   ├── Retrieve customer information
   │
   ├── Inspect transactions
   │
   ├── Determine required action
   │
   └── Execute backend tool
          │
          ├── Refund request
          ├── Support ticket
          └── Account lookup
```

The agent uses deterministic backend tools for operations while Gemini handles natural-language reasoning and interpretation.

---

## ✨ Key Features

### 🤖 Agentic AI

The system uses Gemini function calling to decide when backend tools are required.

The agent can:

- Check customer accounts
- Retrieve transactions
- Investigate duplicate charges
- Check refund eligibility
- Submit refund requests
- Create support tickets
- Retrieve previous conversation context

### 📚 Retrieval-Augmented Generation

SupportFlow AI includes a local knowledge base powered by:

- Gemini Embeddings
- Qdrant
- Semantic search

The bundled documents cover refunds and account security. The file
`subscription_policy.txt` currently duplicates `refund_policy.txt`. Replace it
with an approved subscription policy before relying on subscription answers.

### 🧠 Conversation Memory

Conversations are persisted using SQLite.

The system stores:

- User messages
- Assistant responses
- Conversation IDs
- Customer IDs
- Timestamps

This allows the agent to maintain context across messages.

### 💳 Transaction Investigation

The agent can inspect customer transactions and identify situations such as:

```text
Customer:
Why was I charged twice?

Agent:
→ Check customer
→ Retrieve transactions
→ Identify duplicate transaction
→ Explain the finding
→ Offer refund/support workflow
```

### 💰 Refund Workflow

Refund requests are handled through a backend tool rather than simply being described by the LLM.

Workflow:

```text
Customer request
       ↓
Check transaction
       ↓
Check refund eligibility
       ↓
Create refund request
       ↓
Persist request in SQLite
       ↓
Return refund ID
```

Example:

```text
REFUND-9A0C52B7D643
Status: pending
```

The refund system is intentionally a mock support/payment workflow for demonstration purposes. It does not process real payments.

### 🎫 Support Tickets

The agent can create support tickets when an issue requires escalation.

Example:

```text
TICKET-A31DA620-0C01-4A7C-9043-6DA68F673B5D
Status: open
```

SQLite stores tickets with a unique ID across all customers. New tickets use
the `TICKET-` prefix followed by a UUID. Existing IDs such as `TICKET-0001`
remain valid.

---

## 🏗️ Architecture

```text
                         ┌─────────────────────┐
                         │      Customer       │
                         └──────────┬──────────┘
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │   Next.js Frontend  │
                         └──────────┬──────────┘
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │     FastAPI API     │
                         └──────────┬──────────┘
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │   Gemini AI Agent   │
                         │                     │
                         │  Reasoning + Tools  │
                         └──────────┬──────────┘
                                    │
                    ┌───────────────┼────────────────┐
                    │               │                │
                    ▼               ▼                ▼
              ┌──────────┐   ┌────────────┐   ┌──────────────┐
              │ Customer │   │ Knowledge  │   │ Conversation │
              │  Tools   │   │   Base     │   │    Memory    │
              └────┬─────┘   └─────┬──────┘   └──────┬───────┘
                   │               │                 │
                   ▼               ▼                 ▼
              ┌──────────┐   ┌────────────┐   ┌──────────────┐
              │Customer/ │   │  Qdrant    │   │    SQLite    │
              │Transaction│   │  Vectors   │   │   Database   │
              │   Data   │   └────────────┘   └──────────────┘
              └──────────┘
```

---

## 🧠 Agent Workflow

For every support request, the agent can determine whether it needs additional information or an action.

Example:

```text
User:
"Can I get a refund for my ₦15,000 charge?"

             ↓

Understand request

             ↓

Retrieve customer account

             ↓

Retrieve transaction

             ↓

Check refund eligibility

             ↓

Submit refund request

             ↓

Return refund reference

             ↓

"Your refund request REFUND-0001
has been submitted and is pending review."
```

The LLM does not directly modify the database.

Instead:

```text
LLM
 ↓
Tool selection
 ↓
Backend function
 ↓
Database/API
 ↓
Tool result
 ↓
LLM
 ↓
Final response
```

This separation makes the system easier to control and audit.

---

## 🛠️ Tech Stack

### Backend

- Python
- FastAPI
- Pydantic
- SQLite
- Google Gemini API
- Gemini Function Calling
- Gemini Embeddings

### AI / RAG

- Gemini
- Qdrant
- Retrieval-Augmented Generation
- Semantic Search

### Frontend

- Next.js
- React
- TypeScript
- Tailwind CSS

---

## 📁 Project Structure

```text
supportflow-ai/
│
├── backend/
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── database.py
│   │   │
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── llm_service.py
│   │   │
│   │   └── rag/
│   │       ├── __init__.py
│   │       └── knowledge_base.py
│   ├── memory/
│   │   └── conversation_memory.py
│   ├── tools/
│   │   └── support_tools.py
│   ├── tests/
│   │   └── ...
│   │
│   ├── data/
│   │   └── knowledge/
│   │       ├── refund_policy.txt
│   │       ├── subscription_policy.txt
│   │       └── account_policy.txt
│   │
│   ├── index_knowledge.py
│   ├── test_rag.py
│   ├── requirements-test.txt
│   ├── requirements.txt
│   └── .env
│
├── frontend/
│   ├── app/
│   │   └── page.tsx
│   ├── package.json
│   └── ...
│
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone --branch upgrade/security-foundation https://github.com/mustaphy666/sup.git supportflow-ai
cd supportflow-ai
```

### Backend Setup

Enter the backend directory:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### Offline tests and coverage

From the `backend` directory, use Python 3.12 to reproduce GitHub Actions.
The tests supply their own credentials and use temporary SQLite databases.
They need no `.env` file, running server or paid API calls.

```bash
python -m pip install -r requirements-test.txt
python -m coverage run --branch --source=app,memory,tools -m pytest
python -m coverage report --show-missing
```

For retrieval alone, run `python -m pytest tests/test_retrieval.py`.
These tests use synthetic documents, fixed embeddings and in-memory Qdrant.
They verify ranking, sources and the evidence passed back to the agent.
Live Gemini answer quality and the accuracy of policy text require separate evaluation.

### Environment Variables

Create:

```text
backend/.env
```

Add:

```text
GEMINI_API_KEY=your_gemini_api_key_here
SECRET_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
```

Generate a fresh `SECRET_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Never commit the `.env` file to GitHub.

### Initialize the Database

Run:

```bash
python -c "from app.database import init_database; init_database(); print('Database initialized successfully')"
```

### Optional vector indexing and search

Both commands below call Gemini for embeddings and may incur charges.
Run them manually only when setting up or checking the live knowledge base.

```bash
python index_knowledge.py
```

Search the local index with a live query embedding.

```bash
python test_rag.py
```

### Start the Backend

From:

```text
supportflow-ai/backend
```

run:

```bash
uvicorn app.main:app --reload
```

The API will run at:

```text
http://127.0.0.1:8000
```

FastAPI documentation:

```text
http://127.0.0.1:8000/docs
```

### Frontend Setup

Open another terminal.

From the project root:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

The frontend will normally be available at:

```text
http://localhost:3000
```

---

## 🔌 API Endpoints

| Method | Endpoint                     | Purpose                        |
|--------|-------------------------------|---------------------------------|
| GET    | `/`                           | API health check                |
| POST   | `/chat`                       | Send support message            |
| GET    | `/conversations/{id}`         | Retrieve conversation           |
| DELETE | `/conversations/{id}`         | Clear conversation              |
| GET    | `/customers/{id}`             | Retrieve customer information   |
| GET    | `/customers/{id}/refunds`     | Retrieve refund requests        |
| GET    | `/customers/{id}/tickets`     | Retrieve support tickets        |
| POST   | `/auth/demo`                  | Start a private demo account    |
| POST   | `/auth/demo/staff`            | Staff view of that demo only    |
| POST   | `/auth/staff/login`           | Staff sign-in                   |
| GET    | `/staff/queue`                | Refunds and tickets for staff   |
| POST   | `/staff/refunds/{id}/decision` | Approve or reject a refund     |
| POST   | `/staff/tickets/{id}/decision` | Resolve a ticket               |

---

## 💬 Example Interactions

### Duplicate Charge

```text
User:
Why was I charged twice?

Agent:
→ Checks customer
→ Retrieves transactions
→ Detects duplicate charge
→ Explains transaction
```

### Refund

```text
User:
Can I get a refund for TXN1001?

Agent:
→ Checks transaction
→ Checks refund eligibility
→ Creates refund request
→ Returns refund ID
```

### Account Question

```text
User:
What subscription am I currently on?

Agent:
→ Retrieves customer account
→ Identifies subscription
→ Responds with account information
```

### Policy Question

```text
User:
What is your refund policy?

Agent:
→ Searches knowledge base
→ Retrieves relevant policy
→ Generates grounded response
```

### Escalation

```text
User:
I need help with an issue that cannot be resolved.

Agent:
→ Determines escalation is required
→ Creates support ticket
→ Returns ticket ID
```

---

## 🔐 Safety & Reliability

SupportFlow AI separates reasoning from execution.

The LLM is responsible for understanding requests and selecting tools, while backend functions control actual operations.

The system also includes protections such as:

- Customer ID validation
- Prevention of unauthorized customer lookups
- Duplicate refund-request checks
- Transaction validation
- Tool-based database actions
- Knowledge-base grounding
- Persistent conversation history

The AI is instructed not to invent transaction or refund information.

### How policy answers work

Gemini sees every policy paragraph with an ID and calls `answer_from_policy` with
the IDs that answer the question. The backend checks each ID against the current
files and shows the exact paragraph. Gemini never writes policy wording. An empty
or unknown selection is refused and human review is offered. If Gemini reports that a
passage is only related, it is labelled as the closest text and review is offered. A wrong choice would
still quote real policy text, so relevance has to be measured with the live test.
If Gemini skips the tool, the word matcher described below is the fallback.

This suits a small policy set. Large ones need a search step to shortlist passages.

Score it with your own key. Stop the backend first, because both open `qdrant_data`.

```bash
python evaluate_live.py --limit 5
python evaluate_live.py
python evaluate_live.py --fresh
python evaluate_live.py --transfers
```

Results are saved to `live_results.json`. Do not tune wording rules on its questions.

### Try the demo

**Try the demo** gives each visitor a private copy of a sample customer for two
hours, and a staff view limited to their own requests. Demo data is deleted after a
day. Limits of 30 messages per visitor and 200 per day protect the Gemini quota.

### Staff page

Set `STAFF_EMAIL` and `STAFF_PASSWORD` (12 or more characters) in `backend/.env`,
restart the backend and open `/staff`. Staff approve or reject refunds and resolve
tickets. Every decision is final and needs a note, which the customer sees. The
staff email and time are stored with it. Approval does not move real money.

There is one shared staff account. A real deployment needs separate accounts.

### Money actions need the customer's confirmation

Gemini can propose a refund or dispute but cannot submit one. The reply includes a
command such as `Confirm refund TXN1002`, and the chat shows it as a button. The
backend accepts it only from the signed-in customer and repeats every check first.

Failed transfers follow the record: already reversed, still within 3 days, or overdue
and open to dispute. `REVERSAL_DAYS` is a demo rule, repeated in `transfer_policy.txt`.
It is not a statement of any bank's or regulator's timeline.

Refunds are accepted for 14 days after payment. This is a placeholder set by
`REFUND_WINDOW_DAYS` in `tools/support_tools.py` and repeated in the refund policy.
Demo payment dates are relative to the day the backend starts.

### Offline retrieval evaluation

From `backend`, run `python evaluate_retrieval.py` for a JSON report.
Chat policy lookup and evaluation share a local BM25 paragraph ranker.
It normalizes common word forms and removes duplicate documents. The
optional Gemini/Qdrant whole-document search remains available separately.
Policy lookup needs no embedding calls. Normal chat still uses Gemini for
tool selection and may incur charges.

After a fallback search, the backend replaces model prose with complete excerpts
and source IDs checked against current files and the original question.
It declines if the top match is missing, the query is too vague or important
terms are missing. Recognized policy questions can trigger local lookup if
the model skipped it. In mixed turns the policy response retains ticket and
refund creation receipts. Other account lookup details may require a separate
question. Intent detection and lexical coverage are heuristics. Paraphrases
may be refused, and matching terms alone cannot prove semantic correctness.

Ten manually labeled development questions use IDs of the form
`filename_stem:paragraph`, numbered from 1 after the heading. Review labels
when policies change. Precision divides distinct hits by K, recall divides by
all relevant passages, and reciprocal rank uses the first hit or zero. Scores
average questions equally. Two unanswerable probes check refusal separately.
These small development results cannot estimate live answer accuracy.

Pass `--quotes quotes.json` to check saved citations. Each quote must be a
complete labeled paragraph retrieved in the top three. For example

```json
{"pending":{"source":"refund_policy:4","quote":"Refund requests normally remain pending until they are reviewed and processed."}}
```

### Policy evaluation and human review

The same evaluation command also reports a separate challenge set of 20
answerable questions and 10 unsupported queries. Together with the original
12 this gives 42 offline cases. Inspect `challenge.missed_citations` and
`challenge.unsupported_accepted` before interpreting averages. The challenge
includes conversational paraphrases that lexical matching can miss.
`--quotes` accepts case IDs from either set.
The matcher's wording rules were tuned on this challenge set, so its score is
optimistic. In a December 2026 check, 1 of 12 new questions cited the expected
passage and all 10 new unsupported questions were refused.

Asking for a policy by name, such as "What is your refund policy?", returns every
paragraph of that policy. Questions only about the customer's own plan or refund
are answered from tool results. Only one copy of a repeated charge can be refunded.

Confidence is a rule-based evidence check. High requires a current top
source, exact passages and full coverage of at least two substantive terms.
Low blocks the generated policy answer. This is a heuristic with no calibrated
probability. The service offers a ticket unless one was already created.

When `POST /chat` returns `review_offered: true`, send `Request human review`
as the next message with the same authentication and conversation ID.
Confirmation shares the preceding question as the ticket issue. It creates
an open SQLite support ticket and records the receipt in one transaction.
A stale, missing, duplicate or wrong-owner confirmation returns HTTP 409.
The handoff uses the existing ticket store and sends no external notification.
Startup adds a nullable `review_for` column to existing conversations.

Filter application logs for `policy_decision`. Count decisions by `reason`
to separate lookup errors, empty corpora, missing matches, unverified sources,
vague queries and partial evidence. Divide `unsupported_blocked=1` events by
total decisions for the refusal rate. This counts interventions, not proven
hallucinations. `policy_lookup outcome=failed` records individual failed tool
calls. `policy_review outcome=ticket_created` records confirmations. These
events exclude customer IDs, question text and tool payloads. Log retention
and alerting depend on the deployment.
