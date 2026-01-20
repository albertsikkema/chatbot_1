# Project Name

> Brief description of what this project does.

## Quick Start

1. Click **"Use this template"** → **"Create a new repository"** on GitHub
2. Clone your new repository and run:

```bash
cd my-project/backend && uv sync && cd ..
cp .env.example .env
# Edit .env: set SECRET_KEY, ADMIN_EMAIL (see "Using as Template" below)
make run
```

**Endpoints:**
- API: `http://localhost:8000`
- Docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

**First Login:**
1. `POST /auth/login` with `{"email": "your@email.com"}`
2. Check console for magic link (default `EMAIL_PROVIDER=console`)
3. Visit link to get `access_token`
4. Use as Bearer token in Authorization header

## Using as Template

1. **Create from template:**
   - Click **"Use this template"** → **"Create a new repository"**
   - Clone your new repo: `git clone <your-new-repo-url>`

2. **Update project metadata:**
   - `README.md`: Update title and description
   - `backend/pyproject.toml`: Update `name`, `description`

3. **Configure `.env`:**
   ```bash
   cp .env.example .env
   ```
   Required changes:
   - `SECRET_KEY`: Generate with `openssl rand -hex 32`
   - `ADMIN_EMAIL`: Your admin email (first login becomes admin)
   - `APP_NAME`: Your app name

4. **Optional cleanup:**
   - Delete `thoughts/` folder (AI assistant notes)
   - Delete `api_tools/` if not using Bruno API client

5. **Install and run:**
   ```bash
   make install-hooks  # One-time setup
   make run
   ```

## Frontend Setup

Clone your Lovable project into the `frontend/` folder:

```bash
rm -rf frontend
git clone <your-lovable-repo-url> frontend
```

The `frontend/` folder is gitignored, so both repos stay independent:
- Backend changes → tracked by this repo
- Frontend changes → tracked by Lovable repo

Claude Code can edit both from the project root. See `frontend/README.md` for details.

## Features

- **Authentication**: Magic link (passwordless) with session management
- **User Management**: CRUD with role-based access (admin/regular)
- **Admin Notifications**: Email + Telegram alerts
- **Chat with RAG**: AI chat using PydanticAI + Meilisearch document search
- **Rate Limiting**: Per-IP with reverse proxy support
- **Logging**: Loguru with console + JSON file rotation
- **Error Tracking**: Optional GlitchTip/Sentry integration
- **Code Quality**: Ruff, pre-commit hooks, 80% test coverage

## Tech Stack

| Category | Technology |
|----------|------------|
| Runtime | Python 3.14+, FastAPI, uv |
| Database | MongoDB (Beanie ODM), Meilisearch |
| AI | PydanticAI, OpenAI |
| Email | Resend / SMTP / Console |
| Notifications | Telegram Bot API |
| Quality | Ruff, pytest, pre-commit |

## Development Commands

| Command | Description |
|---------|-------------|
| `make run` | Dev server (hot reload) |
| `make test` | Run tests with coverage |
| `make lint` | Lint with autofix |
| `make format` | Format code |
| `make clean` | Lint + format |
| `make install-hooks` | Setup pre-commit (one-time) |

From `backend/`:
```bash
uv run pytest path/to/test.py::test_function  # Single test
```

## Project Structure

```
frontend/               # Your frontend app (placeholder)
backend/
├── main.py              # FastAPI entry point
├── auth/                # Token generation, session management
├── routers/             # API endpoints (auth, users, chat, documents)
├── models/              # MongoDB document models
├── services/
│   ├── email/           # Multi-provider email (Resend, SMTP, Console)
│   ├── telegram/        # Telegram notifications
│   ├── chat/            # PydanticAI chat agent
│   ├── search/          # Meilisearch RAG
│   └── admin_notify/    # Admin alert orchestration
├── core/                # Config, database, logging, rate limiting
└── tests/               # Unit + integration tests
```

## Configuration

See `.env.example` for all options. Key sections:

- **Email**: Console (dev), Resend, or SMTP
- **Telegram**: Bot token + chat ID for admin notifications
- **OpenAI**: API key for chat feature
- **Meilisearch**: Document search for RAG
- **GlitchTip/Sentry**: Error tracking (optional)

## Documentation

- **API Reference**: `http://localhost:8000/docs` (Swagger UI)
- **Frontend Setup**: `frontend/README.md`
- **Telegram Setup**: `docs/GET_EXISTING_CHAT_ID.md`
- **Telegram Troubleshooting**: `docs/TELEGRAM_TROUBLESHOOT.md`
- **RAG Implementation**: `docs/RAG_IMPLEMENTATION.md`
- **Pre-commit Hooks**: `docs/PRE_COMMIT_HOOKS.md`

## Pre-commit Hooks

```bash
make install-hooks  # One-time setup
```

Runs automatically: linting, formatting, secret detection, tests.

See `docs/PRE_COMMIT_HOOKS.md` for details on configuration, false positives, and bypassing.

## License

[MIT](LICENSE)
