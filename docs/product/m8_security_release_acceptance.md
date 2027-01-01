# M8 — Security audit and release verification (UI freeze)

This is a functional release-hardening milestone. Existing user interface, Vanna
model, SQL allowlist, query service, datasets, reports, dependencies and identity
schema v3 are unchanged. No new third-party packages are required.

## Audit events

The API records HTTP outcomes for password login, logout and changes, MFA
enrollment/verification/revocation, invitations and registration, user
management, AI Analyst queries, saved report operations and unsuccessful
analytics reads. Successful dashboard reads are intentionally omitted to limit
noise. The journal records a UTC Unix timestamp, random request ID, allowlisted
event type, verified actor UUID when available, HTTP status, derived outcome and
elapsed milliseconds. A 202 response is pending rather than success.

No request body, arbitrary URL or query string, credentials, tokens, IP address,
email, attempted username, AI question, generated SQL, report definition or
business result is stored. The actor may be absent for pre-authentication
requests. The journal tracks the API operation outcome; it is not a complete
transactional change history and does not store target user/report IDs.

Storage is a separate SQLite file beside the configured identity database:
`<identity stem>.audit.sqlite3`. It is initialized lazily, has a schema check
and refuses aliases of the identity database. The file is created with mode
0600 on POSIX and should inherit a private service-account ACL on Windows.
There is no change to identity schema, no migration and no business DB access.
Only an authenticated, active administrator who has completed any required
password change can read it through the API; there is no API to modify entries.

Retention is 90 days or at most 100,000 recent rows. Expired records are hidden
from reads and pruned on subsequent writes (not a scheduled purge while idle).
Deleting rows is not forensic erasure, and copies/backups have their own
retention policy. Restrict filesystem access and backup separately.

This is a best-effort local operational journal, not an immutable or
tamper-evident SIEM. Audit storage failures emit a sanitized server warning,
and a completed HTTP operation is not masked or falsely represented as rolled
back. Requests rejected before identity dependency execution may only emit a
sanitized server warning, not a persisted record. Process termination between
operation and logging can lose a record. Monitor those warnings. No claim of
SOC 2, ISO 27001, production security certification or full audit compliance
is made. See OWASP Logging Cheat Sheet for broader deployment guidance:
https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html.

## Admin access (no UI addition in this milestone)

With the backend and frontend running, sign in to the normal workspace as
Admin, then open a new tab in the same browser and origin:

`http://127.0.0.1:5173/api/v1/auth/audit?limit=50`

Returns a JSON object with items, next_before, retention_days and max_events.
For example, filter with `?event=auth.login&limit=20`. To paginate, pass
the returned next_before as `before` alongside the same filter. There is
no multi-role privilege escalation, credential prompt or public audit link.
Access as Viewer/Analyst must return 403; anonymous access must return 401.
The audit response has Cache-Control: no-store. Protected API responses include
X-Request-ID, X-Content-Type-Options, Referrer-Policy and X-Frame-Options.
These API headers are not a replacement for a production TLS/static-site
security policy. Avoid sharing unredacted audit output or actor IDs.

## One-command release validation

Stop both services before running the installer (dry-run; then install).
After successful install, restart the existing FastAPI server on 8000 and
Vite on 5173 using the same settings as before. From the project root, with
the existing venv activated, run:

```cmd
python -m api.release_check
```

The command runs pip check, full pytest, all frontend .test.mjs tests, TypeScript
production build, ESLint, unstaged/staged whitespace checks and seven live probes
against each of the backend and actual frontend proxy. It exits nonzero if any
gate fails. `--offline` runs tests without servers, and `--smoke-only` runs
just live health, dependency readiness and anonymous permission checks. The
probe uses fixed loopback ports, disables proxies/redirects and sends no account
credentials; its denied requests create audit entries.

Local acceptance still requires:
- Existing admin sign-in, invitation creation/use/reuse rejection, password
  change, MFA if configured, Analyst/Viewer restrictions and audit access.
- Recorded Superstore KPI reconciliation, a live Vanna read-only business
  question against the installed Ollama model, report save/reopen/CSV/print.
- Full regression, clean Git diff, review and commit without the private
  identity, audit, MFA key or dataset files.
- Deployment, off-machine TLS, operational backup/recovery and any later dataset
  flexibility are separate milestones. This patch does not provision production.

## Pre-delivery verification

- 87 API and release-check tests passed using isolated FastAPI fixture and
  SQLite stores, including eight new tests (five audit, three release checks).
- 64 frontend Node tests, production build and ESLint passed.
- Ruff passed for touched Python. Local full Python dependency/config/data/model
  tests cannot be certified using the partial source snapshot.
- Direct and Vite-proxied HTTP smoke probes use fixture readiness, not the
  actual installed model or business database. Verify real readiness locally.
- Guarded source installer validates previous M7 invitation baseline, preserves
  file line endings, backs up originals and supports conflict-aware source
  rollback. No runtime storage is modified by installation or source rollback;
  retain any generated audit journal as private data.
