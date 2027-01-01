# MetricLoom BI — enterprise-style identity portal

## Delivered scope

The existing React/TypeScript, Lucide and scoped CSS stack is retained; Tailwind
is not added to the locked dependencies. Split-screen login uses the existing
local wallpaper and logo, an interactive Sales/Analyst sample chart, accessible
email/password and MFA steps, clear disabled provider options, password visibility,
server-derived rate-limit countdown, reduced motion and responsive themes.
All showcase figures are explicitly illustrative. No SOC 2 or ISO 27001
certification is claimed. The actual destinations are Executive Overview and AI
Analyst, not an unimplemented CRM or forecasting application. Admin and Analyst
can choose either; Viewer opens Overview, temporary-password accounts go to
Profile. Backend authorization remains authoritative.

## Deployment and backup

1. Stop all running backend and frontend processes (including reload workers).
2. Run the guarded installer dry-run, then install. It snapshots the recognized
   existing identity database if found at METRICLOOM_AUTH_DB or the standard
   default path, before replacing source. Use the same environment variables
   as the backend. Keep the private snapshot and originals outside Git.
3. Run `python -m api.auth_backup` if the actual backend uses a different
   identity database or if the installer did not find the existing DB. The
   command does not migrate data and should run before first new backend start.
4. Optional but recommended for authenticator enrollment: run
   `python -m api.auth_key_init`. The command creates a 32-byte random key in
   a separate protected file (default: identity DB filename + ".mfa-key").
   It refuses to replace an existing key. Restrict filesystem permissions to
   the service account; protect a backup separately from the identity database.
   Never upload the key, backup, enrollment secret or recovery codes.
5. Restart existing backend and frontend. The first AuthStore initialization
   transactionally migrates schema version 1 to 2, preserving accounts and
   password hashes. New tables store enrollment nonces, hashed challenge and
   trusted-device tokens, last accepted TOTP time step, and hashed recovery
   codes; users gain a nullable unique work email.
6. Existing username and password remain available by default. Admin can assign
   a unique work email to an existing account or new user. Email assignments
   are administrator-provisioned aliases, not verified self-service addresses.
   Changing an assignment revokes that user's sessions and trusted devices.
7. Sign in with username, select workspace, then visit Profile. Set up
   authenticator using your current password, manually add the time-based
   setup key in a TOTP-compatible app, enter its six-digit code, and save all
   eight one-time recovery codes in a secure password manager. Logout, then
   sign in again and verify with a fresh code. HTTPS deployments can choose a
   30-day trusted device; the checkbox is disabled on loopback HTTP.
8. Test viewer and analyst restrictions, theme switch, 320/360/768 px layouts,
   password reset, session expiry, and role selection. Run all local tests and
   build/lint. Do not enable strict domain policy until email aliases are
   provisioned and recovery is established.

### Settings

- METRICLOOM_ENTERPRISE_ONLY=1: work-email login only, common personal domains
  refused. Personal-domain denylist is not exhaustive; use an exact domain
  allowlist for an enterprise deployment.
- METRICLOOM_ALLOWED_DOMAINS=acme.com,example.org: optional allowed email domains.
  Requires assigned email; username sign-in disabled.
- METRICLOOM_SSO_REQUIRED_DOMAINS=acme.com: enforced domain policy blocks local
  passwords (including username aliases). **Do not enable this on real accounts
  until a verified SSO adapter is deployed.** This release has no live SSO
  adapters, so enforced domains cannot sign in. Never set it for your only
  admin account.
- METRICLOOM_MFA_KEY_FILE: optional alternative secret path.
- METRICLOOM_SECURE_COOKIE=1 and HTTPS origins: required outside loopback.
  Trusted-device cookies are available only with Secure cookie mode.

### Security boundaries and recovery

Keep existing opaque random HttpOnly SameSite=Strict session cookies; no JWT or
browser-stored bearer credentials. CSRF tokens are memory-only. Password
throttling uses the same account key across email and username aliases. Challenge
expires in five minutes, enrollment in ten. Verification atomically consumes
challenge, recovery code, and/or time step. Password reset, role/deactivation,
and email changes revoke pending challenges and trusted devices; password reset
does not remove enrolled MFA. Setup and disabling require reauthentication;
disable also requires an authenticator or recovery code. Recovery codes bypass
only the second factor, never the password. Lost key: restore the protected
key backup, or use a saved recovery code and re-enroll. Loss of both key and
all recovery factors requires an operator-supervised recovery process; there is
no unsafe self-service bypass.

TOTP uses RFC 6238-compatible HMAC-SHA1, 6 digits, 30 seconds, adjacent time
steps accepted with replay prevention. Per-enrollment key material derives from
a separately stored master key via HMAC-SHA256. The key file must have restricted
access; it is not an HSM or external secret manager. OTP is not phishing-resistant.
This is a local-first implementation, not a completed enterprise identity audit.

## REST/JSON API contract

All endpoints below are relative to `/api/v1/auth`. Auth responses are no-store.
Use Content-Type: application/json. Public POST requests require the trusted
Origin and X-MetricLoom-Request: 1. Signed-in mutations require Origin plus
X-CSRF-Token. Responses deliberately avoid credential or password-hash disclosure.

| Method and endpoint | Request | Successful response |
|---|---|---|
| GET /methods | none | {enterprise_only, username_allowed, providers:[{id,available}]} |
| POST /discover | {email} | {domain,mode,sso_available:false}, mode=password/sso_required/personal_blocked/domain_blocked |
| POST /login | {username,password} (username accepts assigned email) | 200 SessionInfo, or 202 MFAChallengeInfo without session cookie |
| POST /mfa/verify | {challenge_id,code,recovery:false,trust_device:false} | 200 SessionInfo; sets session cookie, optionally secure trusted-device cookie |
| GET /me | cookie | SessionInfo; does not extend idle timer |
| POST /logout | cookie, CSRF | 204, session revoked |
| GET /mfa/status | cookie | {enabled,configured,recovery_remaining,trusted_devices} |
| POST /mfa/enroll | {password} | {secret,expires_at}, no factor enabled yet |
| POST /mfa/confirm | {code} | {recovery_codes:[8 one-time codes]} |
| POST /mfa/disable | {password,code,recovery:false} | 204 |
| POST /mfa/revoke-devices | cookie, CSRF | 204 |
| PUT /users/{id}/email | {work_email:string or null}; admin only | UserInfo |
| POST /users | existing fields + optional work_email | UserInfo |

SessionInfo:
```json
{
  "user": {
    "id": "opaque-id", "username": "assigned-user",
    "display_name": "Example User", "role": "analyst",
    "active": true, "must_change_password": false,
    "created_at": 1800000000, "work_email": "user@example.org"
  },
  "session_id": "public-session-id", "csrf_token": "opaque-memory-only-token",
  "expires_at": 1800028800, "idle_expires_at": 1800001800
}
```
Role is admin/analyst/viewer, not a client-granted JWT claim. Session cookie is
set only after successful required factors. MFA challenge response:
```json
{"status":"mfa_required","challenge_id":"43-character-random-token",
 "expires_at":1800000300,"trust_available":false}
```
Errors use {"detail":{"code":"...","message":"..."}}. 429 includes Retry-After
seconds. Wrong credentials and factors are generic; 401 for expired or invalid
challenge, 403 for origin/CSRF/role/domain policy, 422 for invalid inputs, 503
for unavailable identity/key service.

### Not enabled: external SSO and passkeys

Microsoft Entra ID, Google Workspace, Okta/SAML, and WebAuthn passkey buttons
are visibly unavailable, with no simulated redirect or authentication. A
future configured OIDC/SAML broker adapter must validate issuer, audience,
signature, expiration, state, nonce, PKCE (OIDC), SAML assertion constraints,
and bind an immutable provider subject to an admin-approved local account.
WebAuthn needs a vetted implementation, RP ID, HTTPS origin, credential
registration/verification, counters and recovery. Planned integration contract:
POST /sso/start {provider,domain}, callback with broker-validated identity,
POST /passkey/options and /passkey/verify. These endpoints are NOT shipped and
must not be advertised as functional. No real provider tenant credentials or
RP configuration were supplied. Do not fabricate certification badges.

## Verification and rollback

61 Node tests, build, lint. 74 API tests expected, including nine new portal
tests. Browser tested real FastAPI and isolated SQLite with sample accounts,
both themes at five widths, keyboard focus, preview switching, password and
email sign-in, MFA enrollment, code and recovery verification, no session
before factor, workspace choice, Viewer restriction, SSO enforced-domain state.
Full original Python suite requires the user's complete Windows project and
environment; the isolated source snapshot lacks some dataset/config modules.

Never source-rollback after schema migration without planning the database
rollback. The installer refuses source rollback if the configured identity
database is schema v2. A v1 snapshot is available from the preflight backup.
Restoring a prior DB may lose subsequent accounts/changes; first stop services
and preserve a fresh v2 snapshot, then consult the operator. No automatic DB
downgrade or restore is performed.

References: RFC 6238 (https://datatracker.ietf.org/doc/html/rfc6238);
NIST SP 800-63B (https://pages.nist.gov/800-63-4/sp800-63b.html).
