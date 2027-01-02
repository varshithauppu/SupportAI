# AI Customer Support Agent

A free-first customer support application with Streamlit customer/admin apps and reusable SQLAlchemy services. FastAPI remains available as an optional API; Streamlit can now call the application services directly.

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

Run the customer and admin Streamlit apps in separate PowerShell terminals from
the project folder. They use the SQLAlchemy services directly and do not need
FastAPI running:

```powershell
.\run_customer.ps1
```

```powershell
.\run_admin.ps1
```

FastAPI remains available for API development and integrations:

```powershell
.\run_backend.ps1
```

The launchers set `APP_ENV=development` and check for port conflicts without
stopping other processes. Stop each app with **Ctrl+C** in its own terminal.
If the optional API is running, its documentation is at
`http://127.0.0.1:8000/docs`.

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
.\.venv\Scripts\python.exe -m pytest -q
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

### Streamlit Community Cloud

The two Streamlit entrypoints can now run without FastAPI. Deploy
`frontend\customer_chat.py` and `frontend\admin_dashboard.py` as separate apps
using `frontend\requirements.txt`; root `requirements.txt` remains the full
backend/development/test environment. `API_URL` is no longer used by these
Streamlit pages.

For each Community Cloud app, select this repository's root, the `main` branch,
and the corresponding entrypoint path above. If the deployment settings allow
choosing a dependency file, select `frontend\requirements.txt`; the root
`requirements.txt` is a compatible superset for environments that only install
the repository-root dependency file. Do not set the app's repository directory
to `frontend`: each entrypoint adds both the repository root (for `app` and
`frontend` package imports) and its own directory (for the existing local
frontend-module imports) to Python's import path.

Both apps must be configured with the same shared database and the same
production authentication and AI settings. Example secret *names* (the
bracketed values are instructions, not usable URLs or credentials):

```toml
APP_ENV = "production"
DATABASE_URL = "<shared SQLAlchemy database URL>"
AUTH_TOKEN_SECRET = "<random secret of at least 32 characters>"
OLLAMA_BASE_URL = "https://<secured Ollama-compatible endpoint>"
OLLAMA_API_KEY = "<endpoint bearer token>"
SEED_DEMO_DATA = "false"
```

Production direct mode rejects a local SQLite database, localhost Ollama, and
weak/missing signing secrets. Configure an HTTPS Ollama-compatible service
reachable from the Streamlit deployment and supporting bearer-token
authentication; the endpoint and token are never logged. Ollama running on a
developer's computer is not reachable from Community Cloud. Do not expose
Ollama's unauthenticated port directly to the internet. Add the selected
database dialect/driver to `frontend\requirements.txt` after choosing the
database provider.

**Cloud storage is not finished by this code migration.** The current
`RagService` uses local Chroma persistent files, and uploaded source documents
use the local `knowledge_base` directory. Separate Community Cloud apps have
separate, non-durable filesystems, so their knowledge indexes and uploads will
not be shared or reliably survive restarts. A shared/persistent Chroma and
document-storage provider, plus its adapter and driver, must be selected and
implemented before deploying either app as a complete production system. No
provider or hosting URL has been assumed here.

The direct runtime initializes tables non-destructively with SQLAlchemy
`create_all`, seeds demo rows only when demo seeding is enabled (disabled by
default in production), and bootstraps an administrator only when both
`ADMIN_USERNAME` and `ADMIN_PASSWORD` are explicitly configured. `create_all`
does not migrate existing schemas. Do not point production apps at an empty or
unverified database. Back up and validate a separate staging copy before any
data migration; these changes do not copy or alter existing database,
ChromaDB, or knowledge-base files.

Select Python 3.12 in deployment settings. Community Cloud does not promise
permanent local files or uninterrupted uptime; the shared database, Chroma,
document store, and Ollama-compatible inference endpoint must each be operated
independently. The FastAPI backend and root requirements remain available for
existing API consumers, but are not required by the local Streamlit launchers.

