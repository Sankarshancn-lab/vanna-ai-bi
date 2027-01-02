# MetricLoom BI V2 — M7 release hardening and deployment readiness

Baseline commit: `fa5d035676e0f7a08b1ff1a3321c646a282ac4bf` (M6).
This is a **local release candidate**; the original roadmap's permanent cloud
deployment remains outstanding until a hosting environment is provisioned and
verified. No public network binding or cloud resources are created.

## Changes

- Add the missing production SPA route `/predictive` (including direct links
  and browser reload); keep unknown API paths and private files inaccessible.
- New local deployment preparation preserves each published imported dataset's
  UUID, metadata and data via independent SQLite backups in private identity
  state. Check the snapshot integrity, canonical schema, metadata count, row
  counts, date range and quality checks. Exclude pending and unrelated files.
  Imported dataset files remain outside the Docker build context.
- Source datasets are not written by the preparation process. Imported
  analytics connections set both query-only and trusted-schema-off pragmas.
- Extend the security journal to include failed predictive requests, without
  request bodies, query parameters or data results.
- Extend live smoke gates from 7 to 12 API checks, and verify all 9 SPA routes
  with expected privacy/security response headers. Local deployment check now
  expects 21/21 gates. Offline release check still expects 7/7.
- Add regressions for real dataset and saved-report binding across copied
  identity state, failed snapshot validation, private endpoints, audit, and
  failing deployment route/header checks.

## Important operational boundaries

- Fresh `prepare` copies the complete published dataset library into the new
  deployment snapshot. Existing deployments are not overwritten.
- `refresh` replaces only the build context and retains the previous build
  and private runtime state. It does not merge native and Docker datasets,
  identities, accounts, MFA, reports, or audit records. Import needed retail
  files into the deployment's own library; do not copy a live SQLite database.
- Datasets are shared across authorized users of a single workspace; this is
  not per-user or multi-tenant dataset access control. Reports remain private
  to their owner. Uploaded data must fit the 21-field canonical retail schema.
- The deployment remains loopback-only, with one application worker, one
  local Ollama service, and a local SQLite/Chroma knowledge store. No claim of
  internet-facing or enterprise multi-tenant readiness is made.
- No dependencies, model, training corpus, business formulas or package
  versions changed in this candidate.

## Candidate verification

- ZIP integrity and embedded M6 commit identity: PASS.
- Frontend logic tests: 85/85 PASS.
- Python source parsing: PASS.
- Targeted isolated tests: two imported datasets preserved with identical
  UUIDs and totals, source bytes unchanged, copied connections read-only with
  trusted schema disabled; corrupt snapshot metadata rejected; all nine
  production SPA routes, including direct predictive links, accessible
  through a synthetic built SPA; unknown API path and hostile Host denied;
  intentional exposure of predictive API fails the new smoke gate.
- Full Python pytest, frontend build/lint, actual Docker image build, live
  Ollama benchmark and authenticated browser acceptance must be rerun in the
  user's Windows environment (the candidate environment lacks the complete
  locked dependencies and a deployed service).
- The input archive excludes root README, compose YAML and Dockerfile, so
  those original files have not been edited or independently inspected here.

## Windows acceptance sequence

Run in the existing clean feature branch from the project root and activated
virtual environment, after verifying and applying the guarded candidate:

```cmd
python -m scripts.verify_predictive_dependencies && python -m api.release_check --offline && python -m scripts.verify_predictive
```

Save the output. Then with Docker Desktop and Ollama available, stop native
backend/frontend processes (ports 8000/5173). If an existing deployment is
running, use `python -m api.deploy_local stop`. For the existing deployment use
`python -m api.deploy_local refresh`, followed by
`python -m api.deploy_local start`. Only if no deployment exists, use
`python -m api.deploy_local prepare` instead of refresh. Never delete private
state merely to apply this release. Wait for the services, then run:

```cmd
python -m api.deploy_local check
```

Expect 21/21 deployment gates. Any failed readiness or anonymous-access gate
blocks acceptance. Verify via the live deployment at http://127.0.0.1:8080:

- Admin and viewer logins, invitation redemption and MFA using authorized test
  identities. Check denied anonymous and unauthorized access.
- Original and imported datasets in Overview, Explorer, AI Analyst,
  Predictive, saved reports and CSV exports. Check invalid dataset ID refusal.
- Direct navigation/reload on /predictive, model results and insufficient
  history. Verify M6 responsive layout, theme and keyboard navigation.
- Confirm report scope, stale response prevention, and read-only query policy.
- Confirm successful login/logout and failed predictive requests appear in
  the audit journal without credentials or query contents.
- Rerun actual numerical LLM evaluation locally:
  `python -m scripts.evaluate_dataset_analyst`. Do not replace model output
  with a stub or use prior results as the current release's result.

Record actual counts, timings and any failed checks below. Do not commit a
claim that unperformed checks passed.

## Permanent hosting acceptance (pending infrastructure decision)

Select a host with persistent local storage and sufficient memory/compute
for the existing Ollama model and analytics dependencies. Before public
deployment, prepare a separate HTTPS configuration with an explicit trusted
host/origin, secure cookies, protected secrets, a private Ollama endpoint,
single-worker storage policy, a backup/restore drill, restart persistence
and network restrictions. Do not publicly expose the loopback development
stack or Ollama API, and do not disable MFA, host validation or TLS to make
deployment work. Use a sanitized sample unless the owner authorizes migration
of the real business data and identities. The current local wrapper and
HTTP deployment command are intentionally not a public cloud configuration.

A permanent deployment is accepted only after a specific host, HTTPS URL,
model, resource costs and authorized data scope are agreed, live deployment
gates pass, authenticated results are verified, and the endpoint remains
available after restart. No cloud service has been provisioned by this
candidate.

## Windows and hosting results

Recorded Windows results (2 January 2027):

- Windows offline release gates: 7/7 PASS.
- Predictive model acceptance: PASS.
- Docker deployment gates: 21/21 PASS.
- Final live LLM benchmark: 30/30 numerically accurate; zero policy rejections; mean successful response time 0.858 seconds.

- Full final authenticated browser acceptance: pending confirmation.
- Permanent cloud hosting: pending; no public HTTPS endpoint provisioned.
- Detailed V2 evidence and release boundaries: [release notes](v2_release_notes.md).
