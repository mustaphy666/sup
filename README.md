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
"Can I get a refund for my $49.99 charge?"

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
```

Generate a fresh `SECRET_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Never commit the `.env` file to GitHub.

### Initialize the Database

Run:

```bash
python -c "from app.database import init_database; init_database(); print('Database initialized successfully')"
```

### Live indexing and search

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

### Offline retrieval evaluation

From `backend`, run `python evaluate_retrieval.py` for a JSON report.
This standard-library BM25 baseline ranks paragraphs from the checked-in
policies. It makes zero provider calls and incurs no API charges. Production
uses whole documents and Gemini embeddings, so the scores and ranking times
apply only to this local baseline.

Ten manually labeled questions use IDs of the form `filename_stem:paragraph`
(numbered from 1 after the heading). Review labels whenever policies change.
Identical documents count once. Precision divides unique relevant hits by K,
recall divides by all labeled passages, and reciprocal rank uses the first
relevant hit or zero. Scores average questions equally. Tests guard the
initial top-one precision and top-three recall. Two unanswered queries are
reported separately to reveal misleading matches.

To check saved evidence, pass `--quotes quotes.json` with entries like
`{"ticket":{"source":"account_policy:5","quote":"unique ticket ID"}}`.
A match requires an exact nonempty substring in a labeled top-three passage.
This checks citations only. It cannot establish that an answer is true.
Scripted agent tests separately check customer isolation after retrieval.
