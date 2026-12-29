# AI Customer Support Agent

A free-first, local customer support portfolio application built with FastAPI, Streamlit, SQLite, Ollama, and optional ChromaDB.

## Features

- Customer chat with persistent conversations and basic sentiment labels
- Demo order lookup with customer authorization
- Ticket creation and human-escalation workflow
- ChromaDB-backed PDF, TXT, and Markdown knowledge indexing
- Protected admin dashboard for conversations, tickets, and documents
- Ollama integration with clear unavailable-state fallback

## Requirements

- Python 3.12 recommended (Python 3.11+ may work; this project was validated with 3.12)
- Optional Ollama for AI-generated responses
- Windows PowerShell or a standard terminal

## Setup

```powershell
cd C:\Users\ushar\OneDrive\Desktop\ai-calling-agent
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` before starting the backend. Set a unique `ADMIN_USERNAME`, a password of at least 12 characters, and an `AUTH_TOKEN_SECRET` with at least 32 random characters. For example, generate a signing secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The configured administrator is created on first startup when the database has no matching staff account. Its password is stored as a scrypt hash; changing the bootstrap environment values later does not change an existing account's password. Administrators can create administrator and support-agent accounts in the dashboard's **Staff** section. Support agents can review conversations and manage tickets, but cannot administer staff accounts or knowledge documents.

When `APP_ENV=production`, startup rejects missing or placeholder bootstrap credentials and an absent, weak, or placeholder token-signing secret. The example values are intentionally placeholders and do not create a usable admin account.
Staff API access uses signed Bearer tokens that expire after one hour. Use HTTPS when exposing the API beyond a trusted local development environment, and never log or commit passwords, tokens, or `.env` values.

In Swagger (`/docs`), execute `POST /admin/login`, copy only the `access_token` value from its response, then select **Authorize** and paste that value without quotes or a `Bearer ` prefix. Swagger adds the prefix when sending protected requests; the login response is not applied automatically.

## Run

Start the API in one terminal:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the customer chat in another terminal:

```powershell
streamlit run frontend/customer_chat.py --server.port 8501
```

Start the admin dashboard:

```powershell
streamlit run frontend/admin_dashboard.py --server.port 8502
```

API documentation is available at `http://127.0.0.1:8000/docs`.

## Demo Accounts and Data

Admin credentials are created from the explicit bootstrap values in `.env`; there are no built-in admin credentials. The example values are placeholders only and will not bootstrap an account. Do not expose `.env` values in logs or source control.

Synthetic demo orders:

| Customer | Order |
|---|---|
| CUST-1001 | ORD-1001 |
| CUST-1002 | ORD-1002 |

Order lookup requires the matching customer ID and is clearly identified as demo data.

## Ollama

Ollama is optional for startup and testing. To enable local model responses:

```powershell
ollama pull llama3.2:3b
ollama serve
```

Set `OLLAMA_MODEL` in `.env` to an installed compatible model. If Ollama is offline or a model is unavailable, chat endpoints return an honest service-unavailable response instead of inventing an answer.

## Tests

```powershell
pytest -q
```

## Project Structure

- `app/api`: FastAPI routes
- `app/services`: chat, AI, RAG, orders, tickets, memory, sentiment, and escalation
- `app/database`: SQLAlchemy models and SQLite setup
- `app/schemas`: API request and response validation
- `app/utils`: document parsing and chunking
- `frontend`: customer and admin Streamlit interfaces
- `knowledge_base`: approved development documents
- `tests`: focused workflow tests

## Deployment and Limitations

This is a demonstration system, not a production support platform. Local Ollama responses require Ollama to run on the host. Free hosting may be unable to run a local LLM and may have limited database persistence. Do not expose the default credentials or synthetic demo data as production records.

