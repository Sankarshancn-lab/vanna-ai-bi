# MetricLoom BI — invitation-only account creation and sign-in polish

## Design and enrollment

The sign-in form is now an elevated, responsive card with email/username tabs,
clear field labels, input icons, a dedicated new-user action and an expandable
section for external providers. The existing illustrative product preview,
wallpaper, light/dark themes, password login, MFA and workspace routing remain.

An active administrator can open Users > Manage invitations and assign a unique
username, work email, display name and Viewer or Analyst role. Generate an
invitation and copy its secret code while it is shown. The recipient opens
Create account, pastes the code, creates and confirms a 15–128-character password
and then signs in normally. They cannot choose a role, username or email.
Administrator accounts remain administrator-provisioned, not invite-created.

Invitation codes are random, one-use, hashed at rest, expire after 24 hours
and can be revoked. The issuer must remain an active administrator. The admin
can inspect recent invitation metadata but cannot recover the original code.
Share codes privately with the intended recipients through an existing trusted
channel. This release does not send email, verify email ownership independently
or provide open self-service signup. Treat codes like credentials. Do not
include them in logs, screenshots or Git. No external identity provider or
passkey integration is newly enabled.

The invite-based registration endpoint does not establish a session, bypass MFA,
allow elevated role selection, or circumvent configured enterprise/SSO domain
policies. Server-side rate limits, transactional single-use consumption, CSRF
for admin mutations and same-origin request validation remain authoritative.
Invite redemption uses a separate per-code throttle and the existing address throttle.

## API contract

All endpoints use /api/v1/auth and the existing session/origin conventions.
Responses are no-store. Admin mutations require valid CSRF tokens.

| Endpoint | Request | Success |
|---|---|---|
| GET /invitations | Admin session | List of invitation metadata, no secrets |
| POST /invitations | {username,display_name,work_email,role} | 201 invitation metadata and invite_code, once |
| POST /invitations/{id}/revoke | Admin session, CSRF | 204 |
| POST /register | {invite_code,password}, trusted origin and request marker | 201 {username,work_email}; no auth session |

## Install and acceptance

1. Stop both frontend and backend, including any reload workers.
2. Run the installer dry-run; on success run installation. The source originals
   and an identity-store snapshot are protected outside Git, if the configured
   identity database is found. Use the same METRICLOOM_AUTH_DB setting as the
   running backend. If an existing DB is not found, stop and verify its location
   and back it up before restarting. Keep both the private identity backup and
   the existing MFA master key backup secure; never upload them.
3. On the next backend startup the identity store migrates transactionally to
   schema v3 while retaining v1/v2 account, session and MFA data. Business data,
   Vanna model, read-only SQL controls and dependency versions are unchanged.
4. Sign in as admin; verify old accounts are still present. Generate a Viewer
   invitation, copy the code, sign out or use a separate private window, create
   the account and sign in. Check Overview access and rejection of AI Analyst
   and Users. Repeat with Analyst; confirm permission to use AI Analyst, not
   Users. Test revocation, reuse rejection, and an invalid code. Confirm old
   username sign-in, email sign-in and MFA remain working.
5. Run the full local Python suite, frontend tests, build and lint.
   Before schema migration, source rollback is available through the installer.
   After migration to v3, source-only rollback is blocked. Preserve a current
   v3 DB snapshot before arranging a reviewed restore of the pre-migration DB;
   restoring old data can remove subsequent account changes.

## Verification in isolated development environment

- 79 API tests passed against the FastAPI/SQLite test fixture (five new
  invitation tests including concurrent redemption, authorization and migration).
- 64 frontend Node tests passed; production build and ESLint passed.
- Ruff passed for touched Python files.
- Browser checks used the real API with isolated sample identities: responsive
  portal at five widths in both themes, provider toggle, focus, actual invitation
  issuance and redemption, Viewer login/denial, email and username login,
  authenticator enrollment and verification, recovery code sign-in, pre-MFA
  session denial and role routing. Zero JavaScript page errors.
- The full original project and real Windows deployment still require local
  acceptance. No certification or production identity audit is claimed.
