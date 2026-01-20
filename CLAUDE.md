# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.


## Codebase Index

**IMPORTANT**: Before searching the codebase with Grep, Glob, or Explore, first read the codebase index:

**`thoughts/codebase/codebase_overview_backend_py.md`**

This index contains:
- **Most Used Symbols**: Top functions/classes by usage count
- **Library Files**: All exports with descriptions and "used by" references
- **API Endpoints**: All REST API routes
- **Dependency Graph**: Which files are most imported

Reading the index first saves tokens and improves accuracy.


## REQUIRED: Read Codebase Index First

**Before starting ANY task**, read these generated index files:

- **`thoughts/codebase/codebase_overview_backend_py.md`** - Complete map of all functions, classes, call relationships
- **`thoughts/codebase/openapi.json`** - FastAPI OpenAPI schema

These files contain the full codebase structure with function signatures, caller information, and dependency graphs. Reading them first prevents unnecessary exploration and ensures accurate understanding.

Regenerate with `/index_codebase`.

## Build & Development Commands

From project root:

```bash
make run             # Run dev server (hot reload)
make test            # Run tests
make lint            # Lint with autofix
make format          # Format code
make clean           # Run lint + format
make install-hooks   # Install pre-commit hooks (one-time setup)
make hooks-update    # Update pre-commit hook versions
```

Or from `backend/` directory:

```bash
uv sync                                      # Install dependencies
uv run fastapi dev                           # Dev server
uv run pytest path/to/test.py::test_function # Single test
```

## Architecture

### Project Structure

```
frontend/               # Lovable frontend (separate git repo, gitignored)
backend/                # FastAPI backend (this repo)
```

### Frontend (Lovable)

The `frontend/` folder contains a separate Lovable.dev project cloned as its own git repo.

**Setup (after using template):**
```bash
rm -rf frontend
git clone <your-lovable-repo-url> frontend
```

**Key points:**
- `frontend/` is in `.gitignore` - the parent repo ignores it
- Frontend has its own git tracking (Lovable syncs to it)
- Both repos evolve independently
- Claude Code can edit both from project root - changes are tracked by the appropriate repo

**Committing frontend changes:**
```bash
cd frontend && git add . && git commit -m "message" && git push
```

### Backend Structure

```
backend/
├── main.py              # FastAPI app entry point, routes
├── auth/
│   ├── service.py       # Token generation, session management
│   └── dependencies.py  # get_current_user, require_admin
├── routers/
│   ├── auth.py          # /auth/* endpoints (login, verify, logout)
│   └── users.py         # /users/* endpoints (CRUD, self-service)
├── models/
│   └── user.py          # User, Session, MagicLinkToken documents
├── services/
│   └── email/           # Email service package (Resend, SMTP, Console providers)
├── core/
│   └── logging_config.py  # Loguru setup, InterceptHandler for stdlib logs
└── middleware/
    └── logging_middleware.py  # Request tracking (ID, timing, status logging)
```

### Logging System

- **Loguru** handles all logging with unified capture of Uvicorn/FastAPI logs via `InterceptHandler`
- Console: Colored output, INFO level, green for INFO
- File: JSON format at `logs/app.log`, rotated at 10MB, 5 backups
- Both handlers use `enqueue=True` for async non-blocking writes
- `diagnose=False` prevents sensitive variable leaking in tracebacks

### Authentication System

**Magic Link (Passwordless) Authentication:**
- Users request login via email (`POST /auth/login`)
- Magic link sent with time-limited token (15 minutes)
- Token verified and session created (`GET /auth/verify`)
- Sessions stored in MongoDB (instant revocation, no stateless JWTs)
- Dual auth: HTTPOnly cookie for web + Bearer token for API clients

**Session Management:**
- 7-day idle timeout with sliding window refresh (extends when < 3 days remaining)
- 30-day absolute maximum lifetime (forces re-authentication regardless of activity)
- Background cleanup task removes expired sessions/tokens every hour
- Sessions validate against database on every request (security over performance)

**Authorization:**
- Role-based access: regular users and admins
- `get_current_user()` dependency checks session cookie or Bearer token
- `require_admin()` dependency enforces admin access
- First user with `ADMIN_EMAIL` becomes admin automatically

**Security Features:**
- Single-use token enforcement via atomic MongoDB operations (`backend/auth/service.py:53`)
- HTTPOnly, Secure, SameSite=strict cookies (CSRF protection)
- Rate limiting on auth endpoints (3/min login, 5/min verify)
- Generic error messages (no account enumeration)
- Timezone-aware datetime handling for MongoDB compatibility

**Key Implementation Details:**
- Atomic token consumption prevents race conditions (see `thoughts/best_practices/authentication-atomic-token-consumption.md`)
- Timezone normalization handles MongoDB naive datetimes (see `thoughts/best_practices/database-timezone-aware-datetime-mongodb.md`)
- Self-registration controlled via `ALLOW_SELF_REGISTRATION` setting
- Orphaned sessions cleaned up when users are deleted

### Email Service

**Multi-Provider Architecture:**
- Supports Resend API, SMTP (iCloud/Gmail), and Console (dev mode)
- Provider selection via `EMAIL_PROVIDER` setting: `"auto"`, `"resend"`, `"smtp"`, or `"console"`
- Queue-above-provider pattern for reliability (see `thoughts/best_practices/async-queue-provider-pattern.md`)
- Background worker processes queue with exponential backoff retry

**Queue System:**
- In-memory `asyncio.Queue` with background worker task
- Fire-and-forget API: `send_magic_link_email()` returns immediately
- Automatic retry on transient failures (max 3 attempts, 2^n backoff)
- Graceful shutdown drains queue (30s timeout) to prevent email loss
- Lifecycle managed in `main.py` lifespan (start on startup, stop on shutdown)

**Provider Selection Logic:**
- `"auto"`: Prefers Resend (if API key set) > SMTP (if configured) > Console
- `"resend"`: Force Resend API (requires `RESEND_API_KEY`)
- `"smtp"`: Force SMTP server (requires `SMTP_HOSTNAME`, `SMTP_USERNAME`, `SMTP_PASSWORD`)
- `"console"`: Log emails to console (dev mode, no actual sending)

**Error Handling:**
- Resend: Retries rate limits (429) and server errors (500), fails fast on auth/validation
- SMTP: Retries connection/timeout errors, fails fast on auth/invalid recipient
- All exceptions logged with sanitized error messages (no credential leakage)

**Key Files:**
- `backend/services/email/__init__.py` - Public API and queue lifecycle
- `backend/services/email/queue.py` - Queue and background worker
- `backend/services/email/base.py` - `EmailProvider` Protocol and `EmailMessage`
- `backend/services/email/factory.py` - Provider selection logic
- `backend/services/email/resend_provider.py` - Resend API integration (async wrapper)
- `backend/services/email/smtp_provider.py` - SMTP integration (aiosmtplib)
- `backend/services/email/console_provider.py` - Dev mode logging

### Telegram Service

**Structure mirrors email service:**
```
backend/services/telegram/
├── __init__.py           # Public API: send_message, start/stop_telegram_queue
├── base.py               # TelegramMessage, TelegramProvider Protocol
├── queue.py              # TelegramQueue with background worker
├── factory.py            # Provider selection
├── bot_provider.py       # Telegram Bot API
└── console_provider.py   # Dev mode logging
```

**Direct Usage:**
```python
from services.telegram import send_message
await send_message("Hello!")  # Sends to TELEGRAM_CHAT_ID
await send_message("Hello!", chat_id="@channel")  # Custom target
```

**Configuration:**
```bash
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...  # From @BotFather
TELEGRAM_CHAT_ID=-1001234567890       # Default chat/group/channel
TELEGRAM_PROVIDER=auto                 # "auto", "bot", "console"
```

### Admin Notifications

**Orchestration layer for admin alerts:**
```python
from services import admin_notify

await admin_notify.telegram("New user registered: user@example.com")
await admin_notify.email("New user registered: user@example.com")
await admin_notify.email("Alert!", subject="Custom Subject")
```

- Telegram: Uses `services/telegram` service
- Email: Uses `services/email` service, sends to `ADMIN_EMAIL`
- Both are fire-and-forget (queued async)

### Chat Service with RAG (PydanticAI + Meilisearch)

**AI Chat with Document Search:**
- PydanticAI agent framework for chat orchestration
- Meilisearch for hybrid search (keyword + semantic embeddings)
- MongoDB for chat sessions and messages (embedded documents)
- Streaming responses via Server-Sent Events (SSE)

**Architecture:**
```
backend/services/chat/
├── agent.py         # PydanticAI agent with search tool
├── service.py       # Chat service with streaming
└── __init__.py

backend/services/search/
├── client.py        # Meilisearch client wrapper
├── service.py       # Document indexing and hybrid search
└── __init__.py

backend/models/chat.py    # MongoDB chat models (Beanie ODM)
backend/routers/chat.py   # /chat/* endpoints (streaming, sessions)
backend/routers/documents.py  # /documents/* endpoints (RAG)
```

**Key Features:**
- **Automatic Summarization**: Long sessions (>20 messages) automatically summarized to manage context windows
  - Trigger: 20 messages (research-backed threshold)
  - Keep recent: 10 messages verbatim (recency bias)
  - Incremental: Only summarizes NEW messages (not full re-summarization)
  - Token savings: ~70% reduction for 31-message sessions
  - See `thoughts/best_practices/chat-incremental-conversation-summarization.md`
- **RAG Tool Integration**: PydanticAI tool for autonomous document search
  - Lazy agent initialization (avoids import-time errors)
  - Singleton SearchService (prevents resource leaks)
  - Graceful degradation (returns empty on search failures)
  - User-scoped search (dependency injection for privacy)
  - See `thoughts/best_practices/rag-pydanticai-tool-pattern.md`
- **Hybrid Search**: Meilisearch combines keyword + semantic search (0.7 semantic ratio for RAG)
  - OpenAI text-embedding-3-small (1536 dimensions)
  - Configurable via `RAG_DOCUMENT_LIMIT`, `RAG_MAX_CHARS`, `RAG_MAX_CONTENT_PER_DOC`
  - Budget-aware truncation (prevents context overflow)
- **Streaming**: SSE with PydanticAI's `run_stream()` and `delta=True` for real-time responses
- **Token Tracking**: MongoDB aggregation for cost analysis per user/session

**Configuration:**
```bash
# OpenAI
OPENAI_API_KEY=sk-your-key
OPENAI_MODEL=gpt-4o
EMBEDDING_MODEL=text-embedding-3-small

# Meilisearch
MEILISEARCH_URL=http://localhost:7700
MEILISEARCH_MASTER_KEY=masterKey123dev

# Chat behavior
CHAT_SUMMARIZATION_TRIGGER=20  # Messages before summarization
CHAT_RECENT_MESSAGES_KEEP=10   # Recent messages kept verbatim
CHAT_RATE_LIMIT=30/minute

# RAG behavior
RAG_DOCUMENT_LIMIT=5           # Max documents per search
RAG_MAX_CHARS=8000             # Total character budget
RAG_MAX_CONTENT_PER_DOC=2500   # Max chars per document
```

**Key Files:**
- `backend/services/chat/agent.py:35-86` - Lazy agent initialization with search tool
- `backend/services/chat/service.py:218-280` - Incremental summarization logic
- `backend/services/search/service.py:113-184` - RAG context formatting with budget management
- `backend/models/chat.py:33-66` - ChatSession with conversation_summary fields

**Docker Compose:**
- MongoDB 8.0 for chat data
- Meilisearch v1.12 for document search and embeddings

### Error Tracking (GlitchTip)

**Sentry-compatible Integration:**
- Uses official `sentry-sdk` with FastAPI integration
- Points to self-hosted GlitchTip instance via DSN
- Disabled by default (requires `SENTRY_DSN` environment variable)

**What Gets Captured:**
- Unhandled exceptions (5xx responses)
- Request context (URL, method, headers minus sensitive ones)
- User context (user_id, email) for authenticated requests
- Request ID for log correlation
- Loguru messages as breadcrumbs
- Performance transactions (10% sampling)

**Privacy/Security:**
- Authorization, Cookie, and X-API-Key headers are filtered
- User context only includes user_id and email
- `diagnose=False` prevents variable leakage in tracebacks

**Configuration:**
```bash
SENTRY_DSN=https://key@glitchtip.yourcompany.com/1
SENTRY_ENVIRONMENT=production  # or staging, development
SENTRY_TRACES_SAMPLE_RATE=0.1  # 10% of transactions
SENTRY_SEND_PII=true  # Include user email
```

**Key Files:**
- `backend/core/error_tracking.py` - SDK initialization and filtering
- `backend/core/config.py` - Configuration settings

### Request Flow

1. Request enters → `LoggingMiddleware` generates request ID, logs incoming
2. Rate limiting middleware checks IP-based limits (SlowAPI)
3. Auth dependency validates session (if protected route)
4. Request processed by FastAPI route
5. Response logged with status code, timing; `X-Request-ID` header added

### Rate Limiting

- **SlowAPI** for per-IP rate limiting with fixed-window strategy
- Default: 100 requests/minute configurable via `RATE_LIMIT_DEFAULT`
- In-memory storage (suitable for single-instance deployments)
- `/health` endpoint exempt from rate limiting
- X-RateLimit-* headers included in responses

**Reverse Proxy Configuration (Caddy/nginx):**
- Uses `get_real_ip()` to extract client IP from proxy headers
- Checks `X-Forwarded-For` (standard) and `X-Real-IP` (nginx)
- **Critical**: Configure your reverse proxy to set these headers

**Caddy Configuration Example:**
```caddyfile
example.com {
    reverse_proxy localhost:8000 {
        # Caddy automatically sets X-Forwarded-For, X-Forwarded-Proto, X-Forwarded-Host
        # No additional configuration needed for rate limiting
    }
}
```

**Nginx Configuration Example:**
```nginx
location / {
    proxy_pass http://localhost:8000;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header Host $host;
}
```

**Security Note**: The application trusts `X-Forwarded-For` headers. Only use behind a reverse proxy you control. Direct exposure to the internet allows clients to spoof their IP by setting this header.

**Storage Options**:
- Current: In-memory (limits don't persist across restarts)
- For multi-instance: Switch to Redis by modifying `storage_uri` in `core/rate_limiting.py`

**Best Practices**:
- See `thoughts/best_practices/security-proxy-aware-rate-limiting.md` for detailed guidance on proxy-aware IP detection, security considerations, and deployment patterns

## Code Style

- Python 3.14+, managed by `uv`
- Ruff for linting/formatting (88 char line length)
- Double quotes, space indentation

## Pre-commit Hooks

**Setup**: Run `make install-hooks` once after cloning.

**What runs automatically**:
- **On commit**: File hygiene, secret detection (Gitleaks), Ruff lint/format, tests, cleanup
- **On push**: Full test suite with 80% coverage requirement

**Configuration**: `.pre-commit-config.yaml` - all hooks version-pinned

**Bypass (sparingly)**: `git commit --no-verify`

**Gitleaks false positives**:
- Inline: `# gitleaks:allow` comment
- Persistent: Add fingerprint to `.gitleaksignore`
- Configuration: `.gitleaks.toml` has allowlists for dependencies, test files, placeholders
