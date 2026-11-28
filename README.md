# LibTrack — Secure Multi-User Library Management

CSE309 final project. FastAPI backend + React/TypeScript (Vite) frontend, deployed
together on Vercel, with a Supabase PostgreSQL database.

```
backend/      FastAPI app (all routes under /api), SQLAlchemy models, Alembic migrations
frontend/     React + TypeScript + Vite
vercel.json   /api/* -> backend, everything else -> frontend
```

## Features

- **Authentication** — signup, login, logout; Argon2id password hashing with a
  server-side pepper; 15-minute JWT access tokens (user id, role, session id);
  rotating refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie with
  reuse detection; list and revoke your sessions; profile update and password
  change (current password required, failed attempts audited).
- **RBAC** — roles `user` and `admin` stored in the database and enforced on the
  server for every request (`backend/core/rbac.py`). Users only see and change
  their own records; other users' records return 403/404. An admin cannot change
  their own role or ban another admin; a banned user is rejected on the next request.
- **Shared groups (books are the main resource)** — a book is a library catalogue
  book, a personal book, or a group book. Group members have their own
  `create / edit / assign` permissions; only the owner can rename/delete the group
  or manage members.
- **Admin dashboard** — statistics (incl. last 7 days), user list with search,
  filters and pagination, user detail (books, groups, sessions, activity), ban/unban
  with reason, bulk ban/unban, role change, session revocation, content moderation
  (hide/unhide/delete books, delete groups, one or many), activity log with filters,
  security view (failed logins by IP and account), CSV exports that respect filters.
- **Security** — input validation, consistent JSON errors without stack traces,
  login rate limiting (per email and per IP), security headers, CORS limited to
  configured origins, audit log with user, IP, browser and time.

## Running locally

Requirements: Python 3.10+, Node.js 22+.

```bash
# Backend (terminal 1)
cd backend
python -m venv venv
venv\Scripts\Activate.ps1          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # then fill in DATABASE_URL, JWT_SECRET, PASSWORD_PEPPER
fastapi dev main.py

# Frontend (terminal 2)
cd frontend
npm install
npm run dev                        # http://localhost:5173 (proxies /api to :8000)
```

API documentation: http://localhost:8000/api/docs (deployed: `https://<your-app>.vercel.app/api/docs`).

## Configuration

All settings come from environment variables; see `backend/.env.example`.
Secrets are never committed — only `.env.example` is in the repository.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Supabase PostgreSQL connection string |
| `JWT_SECRET` | Signs access tokens (≥ 32 random characters) |
| `PASSWORD_PEPPER` | Mixed into every password hash (≥ 32 characters, identical everywhere) |
| `ACCESS_TOKEN_MINUTES` | Access token lifetime, max 15 |
| `REFRESH_TOKEN_DAYS` / `SESSION_MAX_DAYS` | Refresh idle lifetime (7) / absolute session lifetime (30) |
| `COOKIE_SECURE` | Secure flag on the refresh cookie (`true`) |
| `PROXY_MODE` | `vercel` on Vercel, `none` locally |
| `CORS_ORIGINS` | Extra allowed origins (empty = same origin only) |

## Database (Supabase)

Schema changes are Alembic migrations in `backend/alembic/versions/`:

| Revision | Change |
|---|---|
| 0001 | Baseline: existing `books` table |
| 0002 | `users`, `audit_logs` |
| 0003 | `user_sessions`, `refresh_tokens` |
| 0004 | `groups`, `group_members` |
| 0005 | Book ownership, sharing and moderation columns (additive, nullable) |
| 0006 | Block Supabase's public Data API from `books` (RLS, no data change) |

Tables created by 0002–0004 have Row Level Security enabled with no policies and
no privileges for Supabase's `anon`/`authenticated` roles, so they are only
reachable through the FastAPI backend.

```bash
cd backend
python -m alembic stamp 0001        # existing database: record the books table as the baseline
python -m alembic upgrade head      # apply 0002 ... 0006
python -m scripts.create_admin --email admin@example.com --name "Admin"   # first admin (optional)
python -m scripts.seed_demo         # demo accounts and sample data (re-running is safe)
```

## Demo accounts

Created by `scripts/seed_demo.py`. All demo accounts share one demo password,
which is provided separately (it is never stored in this repository).

| ID | Email | Role | Notes |
|---|---|---|---|
| 1 | admin1@example.com | admin | |
| 2 | admin2@example.com | admin | |
| 3 | user1@example.com | user | owner of "Demo Book Club" (group 1), has a personal book |
| 4 | user2@example.com | user | group member: create + edit + assign |
| 5 | user3@example.com | user | group member: view only |

Sample data:

| Book ID | Title | Type |
|---|---|---|
| 8 | Murgi | library catalogue (existing midterm book) |
| 10 | Clean Code | library catalogue |
| 11 | The Pragmatic Programmer | library catalogue |
| 12 | Atomic Habits | personal book of user1 (ID 3) |
| 13 | Dune | group book of "Demo Book Club", assigned to user2 (ID 4) |
| 14 | Neuromancer | group book of "Demo Book Club" |

## Main API endpoints

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/signup`, `/login`, `/refresh`, `/logout` |
| Account | `GET/PATCH /api/users/me`, `POST /api/users/me/password` |
| Sessions | `GET /api/sessions/me`, `DELETE /api/sessions/{id}`, `DELETE /api/sessions/others` |
| Books | `GET/POST /api/books`, `GET/PUT/DELETE /api/books/{id}`, `GET /api/books/stats` |
| Groups | `GET/POST /api/groups`, `GET/PATCH/DELETE /api/groups/{id}`, `GET /api/groups/{id}/books`, `POST/PATCH/DELETE /api/groups/{id}/members[/{user_id}]` |
| Admin | `/api/admin/stats`, `/users`, `/users/{id}`, `/users/{id}/ban`, `/unban`, `/role`, `/sessions/revoke`, `/users/bulk`, `/books`, `/books/{id}/hide`, `/unhide`, `/books/bulk-delete`, `/groups`, `/groups/{id}`, `/groups/bulk-delete`, `/audit-logs`, `/security`, `/export/{users,books,audit-logs}.csv` |

Full, interactive documentation is at `/api/docs`.

## Tests

Automated pytest tests live in `backend/test_*.py` (login, token rejection,
RBAC rules, groups, admin, account). Opt-in smoke tests against the real
Supabase database are in `live_tests/` and run inside a transaction that is
always rolled back:

```bash
LIBTRACK_LIVE_TESTS=1 python -m pytest live_tests --live
```

## Deploying to Vercel

1. Import the repository in Vercel (Root Directory `./`).
2. Set the environment variables above in Vercel, with `PROXY_MODE=vercel`.
3. Apply the migrations to Supabase (see above) before the first deploy.
4. Every push to `main` redeploys automatically.
