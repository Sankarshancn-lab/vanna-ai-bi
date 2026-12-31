# MetricLoom BI — M4 local identity and access control

## Scope

- Separate SQLite identity store, by default `%USERPROFILE%\.metricloom-bi\auth.sqlite3` on Windows (not the repository, Superstore DB, or ChromaDB). No identity database or credentials are included in source control.
- CLI-only first administrator creation; no default passwords, public registration, or login bypass.
- Admin: overview, Analyst, profile, user management. Analyst: overview, Analyst, profile. Viewer: overview and profile only. Backend dependencies enforce these permissions directly, including manual API calls. All roles see the same authorized Superstore dataset; this is not row-level or tenant isolation.
- Administrators create accounts, change roles, disable/enable users and reset temporary passwords. They cannot disable, demote or reset their own admin account through user management. Password changes and role/account changes revoke relevant sessions. Temporary-password accounts must change their password before using the business workspace.
- Passwords: 15–128 characters, random salted PBKDF2-HMAC-SHA256 (600,000 rounds), constant-time digest comparison. Persistent account/address login throttling. Store random session-token digests, not the raw bearer tokens. Session cookies are HttpOnly, SameSite=Strict and host-only; server-side 8-hour absolute and 30-minute inactivity expiry with logout invalidation. Login has explicit origin and request-header checks; protected mutations require an origin and session CSRF token. Protected API responses are no-store.
- Browser history of Analyst answers is scoped to the current authenticated session. Legacy unscoped history is removed on authentication; export needed prior analyses before installing. Logout, expiry and switching identity clear old tab history when detected. No server-side history, persistent saved reports, or audit-log module is introduced here.
- No changes to business database, validated SQL policy, Vanna knowledge, Ollama model, or dependency versions. Health and existing dependency readiness remain public. No public deployment or HTTPS configuration is implied.

## Install and start on Windows

Stop the existing backend with Ctrl+C in its own CMD window before changing source. Keep Ollama running. From project root, activate the existing virtual environment, run the installer dry-run, then install. Run these checks:

```cmd
cd /d "C:\Users\Asus\Vanna AI\frontend"
node --test tests/overview_logic.test.mjs tests/overview_stage3.test.mjs tests/analyst_logic.test.mjs tests/auth_logic.test.mjs
npm run build
npm run lint
cd /d "C:\Users\Asus\Vanna AI"
python -m pytest -q
python -m ruff check .
python -m pip check
git status --short --untracked-files=all
```

The existing 287 Python tests are retained, with real authenticated fixtures for protected integration endpoints, plus 12 new identity tests (299 expected if the baseline has not changed). No authentication override bypasses the real routes in the application.

Create the first admin once; choose your own strong unique password. Type it into the hidden terminal prompt, never paste it in a chat or command argument:

```cmd
python -m api.auth_bootstrap --username admin --name "Sankarshan C N"
start "MetricLoom Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000"
```

If Vite is not already running, start it in the frontend directory:

```cmd
cd frontend
start "MetricLoom Frontend" cmd /k "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"
```

Use `http://127.0.0.1:5173`. Keep the same host throughout to avoid mismatched cookies. Anonymous API checks:

```cmd
curl.exe --max-time 15 -i http://127.0.0.1:5173/api/v1/health
curl.exe --max-time 15 -i http://127.0.0.1:5173/api/v1/analytics/overview
curl.exe --max-time 15 -i http://127.0.0.1:5173/api/v1/auth/me
```

Expected status: 200, 401, 401. The dashboard and Analyst require login. Swagger is still visible locally; authenticated POST calls require the session CSRF header as well as the cookie and trusted Origin.

## Real Windows browser acceptance

1. Open the workspace in a new private window. Confirm sign-in page and anonymous API 401; verify wrong credentials are rejected and correct credentials work. Never print or share the password, cookie or CSRF token.
2. Admin Overview: confirm revenue $2,297,200.86, profit $286,397.02, 5,009 orders, 793 customers. Analyst: ask *Show revenue and profit by region.* Confirm real SQL result (4 rows, West revenue $725,457.82), charts, table, SQL, CSV and refresh. The existing M2 filters and M3 functionality must work after login.
3. Users: create a test Viewer using a unique temporary password. In a separate private browser window, sign in as Viewer. It must force the Profile password change. Use a different new password; sign in again. Overview must work and both Analyst and Users must be absent from navigation. Direct /analyst and /admin/users must deny access.
4. Create a test Analyst, change temporary password at first login, confirm Analyst works but user management is denied. Using the Admin account, change their role to Viewer or disable them. Switch to the other window, refresh or focus it; the revoked session must no longer work.
5. Test password reset (forces change and revokes previous session); logout (the prior cookie is no longer valid); verify per-session Analyst history is not restored to another sign-in. Disable unused test accounts. Verify profile and users in dark/light and desktop/mobile layouts.
6. Keep the source backup path. Review the Git changes, do not commit credentials, account DB or data. If source rollback is necessary, stop the backend first; the identity database is deliberately not deleted or altered by source rollback. Retain it for recovery, or remove test accounts through Admin. Protect the database and its backups using OS permissions.

## Production limitations and configuration

This is the **single-workspace, loopback-only** local release. Local HTTP cannot use the Secure cookie attribute. For a later HTTPS deployment configure `METRICLOOM_SECURE_COOKIE=1`, `METRICLOOM_AUTH_ORIGINS=https://your-approved-workspace-host` and a protected persistent absolute `METRICLOOM_AUTH_DB` path. Do not expose the local configuration remotely or bind the backend directly to a public interface. Real HTTPS/reverse-proxy validation, trusted forwarded-header configuration, secrets/volume backup, audit monitoring, password recovery/MFA, tenant or row-level access, and production review are outside M4. No public deployment is certified. Keep the identity DB private and backed up; the bootstrap refuses an existing initialized store.

## Pre-delivery evidence

| Check | Result |
|---|---|
| Frontend regression and authentication logic | 46 passed (41 existing, 5 new) |
| TypeScript production build / ESLint | Pass |
| Targeted API suite (real temporary identity store + existing auth-protected endpoints; fixture config) | 40 passed including 12 new auth tests |
| Ruff on changed Python files | Pass |
| Chromium against the actual API and temporary identity DB, fixture business records and fixture Analyst response | Login/CSRF, overview, Analyst/history, account creation, temporary-password change, direct Viewer restrictions, logout/history isolation, responsive Admin and theme passed; no page errors |

The uploaded archive excludes the live configuration, Superstore DB, training corpus and Ollama runtime. Isolated tests use synthetic data only in the external QA harness, not in the application or delivered installer. The complete Windows suite, real data acceptance, installer application and Git commit are the final local gate.
