# M9 — Local Docker deployment

M8 local validation: 346 Python and 64 Node tests passed on the user's Windows
project, followed by all 14 live HTTP checks after restarting both servers.
Manual feature acceptance is separate. M9 retains the existing React UI, Vanna
AI, SQL policy, dependencies and model.

## Architecture and scope

One multi-stage Docker image compiles React with the existing npm lockfile and
installs the Python API requirements using the existing lock as constraints.
FastAPI serves the production SPA and the unchanged API on one origin; the
Vite development server is not needed. The image runs as a non-root user, root
filesystem is read-only, capabilities are dropped, and only
`127.0.0.1:8080` is published. This is for local Windows Docker Desktop
Linux-container demonstration/deployment. It is not a public or LAN deployment.
HTTPS, secure cookies, a TLS ingress, production monitoring and infrastructure
hardening require their own review. Do not change the port mapping or cookie
policy to expose this local HTTP deployment to other machines.

The existing Windows Ollama service remains running. The container connects
through `http://host.docker.internal:11434`; model name stays
`qwen2.5-coder:3b`. No model download or retraining is initiated by preparation.
Container access to the Windows service depends on Docker Desktop connectivity.
If it cannot reach Ollama, do not indiscriminately open the Ollama port to the
network; inspect Docker Desktop/host firewall and local binding first.

## Prepare once (native services must be stopped)

From the project's root in CMD, activate the existing Python virtual environment.
Start Docker Desktop in Linux container mode and leave the existing Ollama
service running. Stop the native backend and Vite with Ctrl+C.

```cmd
python -m api.deploy_local prepare
```

Preparation refuses an existing deployment folder and requires the actual
native schema v3 identity store with an active administrator. Use the same
environment variables you used for the native authentication service. An
existing HTTPS cookie policy is not downgraded. If preparation reports a
missing key for enrolled MFA accounts, restore the correct private key first;
do not regenerate it.

It creates `%USERPROFILE%\MetricLoom-BI-deployment` OUTSIDE Git, with a
sanitized build context and independent private runtime storage:
- Source-only build folder: existing API, source modules, frontend sources,
  generated schema/path configuration and exact dependency manifests. No raw
  business database, identity database, MFA key or vector store is included
  in the Docker build context.
- Data: SQLite backup of the existing business database and the exact
  fingerprinted training corpus snapshot. This mount is read-only at runtime.
- Chroma: a copy of the existing fingerprinted knowledge store, not retrained.
  If present the standard local ONNX embedding cache is copied too. If absent,
  Chroma may download the embedding model on its first actual query; this is
  distinct from Ollama.
- Identity: a consistent backup of existing accounts, MFA credentials and
  recovery metadata, reports and audit databases if present. The existing
  separate 32-byte MFA derivation key is copied if present. ONLY in the deployment
  copy, sessions, trusted devices, pending MFA challenges/enrollment, login
  attempt counters and outstanding invitation codes are invalidated, requiring
  fresh sign-in. Native files are unchanged. Already enrolled users keep their
  password and MFA. An administrator can issue fresh deployment invitations.

Do not share, upload or commit the deployment directory; it contains private data.
Store it on a user-protected filesystem. Keep native services stopped while
using the Docker copy; the two environments do not synchronize account/report
changes. Stopping the container does not discard the copied runtime state.
There is intentionally no automatic merge, reset or re-copy command.

## Build and run

```cmd
python -m api.deploy_local start
python -m api.deploy_local status
python -m api.deploy_local check
```

The first build may take several minutes and require network access for base
images and npm/Python packages. The local Docker context and Linux engine are
checked before Compose actions. The start command validates Compose config
before building, then launches in the background. Wait for the app to finish
starting before check. The check command validates seven API gates and three
built SPA routes, including authentication denial when anonymous. It does
not authenticate or fabricate a model answer.

Open http://127.0.0.1:8080 and sign in again. Verify the existing admin, Viewer
and Analyst access, MFA if enabled, report read/save, dataset counts, original
Executive overview numbers ($2,297,200.86 sales; $286,397.02 net profit with
all filters cleared), and an actual AI Analyst question. Generated SQL and
database-calculated answer must remain consistent. Test a browser refresh on
/reports and /admin/users. Do not claim M9 accepted until actual image build,
container readiness, ten deployment gates and authenticated smoke pass.

Troubleshooting:
```cmd
python -m api.deploy_local logs
python -m api.deploy_local status
python -m api.deploy_local stop
```

Stop uses Compose down without removing private bind-mounted data. After
stopping, native Uvicorn and Vite can be restarted with their original settings.
Keep the deployment directory as private deployment state. For backup stop
the app and make a protected copy of state/ and policy.json; treat the MFA key
as a secret. Never publish the state or backup in Git. Rebuilding the prepared
source context is not a source synchronization operation: later source upgrades
need a separately reviewed refresh/migration of the deployed image and state.

## Validation and limitations

Nine new local fixture tests cover consistent SQLite snapshots, preserved
credentials and reports with session invalidation, missing MFA key, sanitized
build context, corpus fingerprint checking, same-origin SPA/API access with
actual authentication and audit, existing-directory refusal, remote Docker
endpoint rejection and end-to-end source/state preparation. Compose YAML
structure checked: loopback mapping, read-only business data, no auto-created
bind directories, read-only root and dropped capabilities.
Existing development workflow remains unchanged. No Docker engine is available
in the delivery environment: actual Docker build, OS-specific pip resolution,
Windows file-sharing permissions, container connectivity to host Ollama and
real model execution remain local acceptance tasks.
