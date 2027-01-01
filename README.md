<div align="center">

<img src="frontend/src/assets/metricloom-icon.png" alt="MetricLoom BI logo" width="88" />

# MetricLoom BI

**AI-powered Sales & Business Intelligence**

Business clarity. Better decisions.

**v1.0 · Vanna AI · React · FastAPI · SQLite · Docker**

[Features](#features) · [Architecture](#architecture) · [Getting started](#getting-started) · [Validation](#verification-and-validation) · [Documentation](#documentation)

</div>

> **Release status:** Core application implemented and validated locally. The source is published on GitHub; public HTTPS hosting is not yet configured. Access to the business workspace requires an authorized account.

## Overview

MetricLoom BI is a local-first business intelligence application that transforms recorded retail transactions into interactive dashboards, curated business analyses and natural-language SQL queries. Built as the standalone **SQL Business Intelligence with Vanna AI** internship project at Cynaris Solutions, it integrates data engineering, analytics, AI-assisted querying, access control and a modern web interface.

**Design principle:** AI generates SQL; the database calculates the answer. The application displays the returned data rather than asking the language model to invent business figures.

## Features

| Module | Capabilities |
| :--- | :--- |
| **Executive overview** | Revenue, profit, margin, orders, customers and average order value; interactive time-series charts, comparison periods, filters and cross-filtering. |
| **Business explorer** | Sales, profitability, customer, product, regional and shipping analytics; configurable grouping, ranking, loss filters, bar charts, scatter plots and detailed tables. |
| **AI Analyst** | Ask questions in plain English, generate and inspect SQLite SQL, execute validated read-only queries, view appropriate charts and tables, and export results. |
| **Saved reports** | Save private report definitions, reopen them against the current database, rename or delete them. Export CSV and print executive reports. |
| **Dataset information** | Recorded date range, entity counts, schema and indexes, and SQL-backed data-quality checks. |
| **Identity & security** | Username/work-email sign-in, administrator-issued invitations, role-based permissions, TOTP MFA, recovery codes, trusted-device management, session revocation and audit events. |
| **User experience** | Responsive layouts, dark/light appearance, branded split-screen authentication, interactive illustrative product preview, loading, empty and error states. |
| **Deployment** | Local native development plus a Docker image serving the compiled frontend and the FastAPI backend on the same origin. |

## Dataset and verified business results

The reference implementation uses the **Sample Superstore** dataset, normalized into the SQLite `order_items` table.

| Metric | Reference value |
| :--- | ---: |
| Recorded period | 3 Jan 2014 – 30 Dec 2017 |
| Order lines | 9,994 |
| Schema fields | 21 |
| Distinct orders | 5,009 |
| Distinct customers | 793 |
| Distinct products | 1,862 |
| Total revenue | $2,297,200.86 |
| Net profit | $286,397.02 |
| Net profit margin | 12.47% |
| Average order value | $458.61 |
| Loss-making order lines | 1,871 |
| Combined negative line profit | −$156,131.29 |

Values are for the original full-history selection in USD. Filtered views recalculate their results. Distinct entity counts are not additive across groups. Recorded sales already represent line revenue and are not multiplied by quantity.

The reference schema is deliberately constrained to retail sales and shipping data. Arbitrary dataset upload, automated column mapping and dataset switching are future work.

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript workspace"] --> API["FastAPI REST API"]
    API --> AUTH["Authentication, RBAC and audit"]
    AUTH --> ID["Private identity, audit and report stores"]
    API --> CURATED["Curated analytics and reports"]
    API --> QUERY["Vanna AI query service"]
    QUERY --> VECTOR["ChromaDB schema and SQL knowledge"]
    QUERY --> LLM["Local Ollama<br/>qwen2.5-coder:3b"]
    QUERY --> GUARD["SQL parser + read-only policy"]
    GUARD --> DB[("SQLite · order_items")]
    CURATED --> DB
    DB --> RESULTS["Recorded KPI values and query results"]
    RESULTS --> UI
```

### Natural-language query workflow

1. An authenticated, authorized analyst submits a business question.
2. Vanna retrieves relevant schema information and training examples from its fingerprinted ChromaDB knowledge store.
3. The local Ollama model generates candidate SQLite SQL without being given raw database query results.
4. The SQL security layer validates the statement and enforces allowed tables, columns, functions and read-only execution.
5. SQLite calculates the results. The API returns the SQL, result rows, truncation metadata and observed execution timings.
6. The interface presents compatible charts or tables and allows CSV export.

Example questions:

- What is the total revenue and net profit?
- Show monthly revenue trends.
- Which five products generated the most revenue?
- Which product subcategories generated an overall loss?
- Show the profit margin percentage for each region.

## Technology stack

| Layer | Technologies |
| :--- | :--- |
| Frontend | React, TypeScript, Vite, Recharts, Lucide icons, TanStack Query, CSS |
| Backend | Python 3.11, FastAPI, Pydantic, Uvicorn |
| AI and retrieval | Vanna AI 0.7.9, Ollama, Qwen2.5-Coder 3B, ChromaDB |
| Data and SQL | Pandas, NumPy, SQLite, SQLGlot |
| Verification | Pytest, Node.js test runner, ESLint, TypeScript compiler |
| Local deployment | Docker, Docker Compose, multi-stage build |

## Security and access control

| Permission | Admin | Analyst | Viewer |
| :--- | :---: | :---: | :---: |
| Overview, explorer and dataset information | Yes | Yes | Yes |
| Own saved reports and available exports | Yes | Yes | Yes |
| Natural-language AI Analyst | Yes | Yes | No |
| User administration, invitations and audit access | Yes | No | No |

The backend enforces access independently of the navigation interface. All authorized roles access the same business dataset; this release does not implement tenant or row-level data isolation.

Security controls include:

- Salted PBKDF2 password hashing, login throttling, opaque server-side sessions and HttpOnly cookies.
- Origin validation, CSRF protection for authenticated mutations and session revocation when relevant account settings change.
- Administrator-controlled account creation and single-use, expiring invitation codes.
- Authenticator-app MFA, recovery codes and revocable trusted devices.
- SQLGlot validation of one permitted SELECT, SQLite read-only access and an authorizer for permitted data operations.
- Limits of 500 characters per question, 10,000 bytes per SQL statement, 1,000 returned rows and a five-second database execution deadline.
- Private report ownership, spreadsheet formula protection in CSV exports, and privacy-conscious security audit records.

These controls reduce risk; they do not establish universal AI correctness, security certification or internet-facing production readiness. Microsoft Entra ID, Google Workspace, Okta/SAML and passkeys are displayed as unconfigured sign-in options, not working external identity integrations.

## Repository structure

```text
vanna-ai-bi/
├── api/                     # FastAPI endpoints, authentication and deployment
│   ├── auth/                # Identity, sessions, MFA and invitations
│   ├── analyst.py
│   ├── overview.py
│   ├── explorer.py
│   ├── dataset.py
│   ├── reports.py
│   └── deploy_local.py
├── src/                     # Data engineering, Vanna and SQL security
├── frontend/
│   ├── src/                 # React pages, components, features and assets
│   └── tests/               # Frontend logic regression tests
├── tests/                   # Python and API tests
├── docs/product/            # Architecture, milestones and acceptance evidence
├── requirements.txt
├── requirements-api.txt
├── requirements-lock.txt
├── Dockerfile.metricloom
└── compose.metricloom.yaml
```

## Getting started

### Prerequisites

- Windows CMD, Python 3.11.9 and Node.js 24 with npm.
- Git and Ollama running locally with the `qwen2.5-coder:3b` model.
- The authorized Superstore source data, validated project database and corresponding trained Vanna knowledge store.
- Docker Desktop in Linux-container mode for containerized operation.

Private runtime data, account databases, credentials, MFA keys and trained knowledge-store snapshots must be provisioned separately and kept out of Git. A repository clone alone is not a fully prepared data environment.

### 1. Clone and install dependencies

For a new checkout, run:

```cmd
git clone https://github.com/Sankarshancn-lab/vanna-ai-bi.git
cd vanna-ai-bi
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-api.txt -c requirements-lock.txt
cd frontend
npm ci
cd ..
```

For an already initialized checkout, use the existing virtual environment and lockfiles instead of recreating the environment.

### 2. Prepare the local runtime

Start Ollama and verify that the model is installed:

```cmd
ollama list
```

If that model is missing, install it using `ollama pull qwen2.5-coder:3b`. Prepare the authorized reference dataset, database and fingerprinted knowledge store using the project's data and Vanna pipeline before starting the UI. Match the paths in the project's configuration. Do not substitute an unrelated database or retrain over an existing knowledge store without validating the results.

Create the first administrator **only for a fresh identity store**; enter a strong unique password at the interactive prompt:

```cmd
python -m api.auth_bootstrap --username admin --name "Workspace Administrator"
python -m api.auth_key_init
```

Keep the existing identity store and MFA key for an initialized workspace. Back them up privately. Never replace a missing MFA key for previously enrolled users with a new one.

### 3. Run in development mode

From the project root in CMD, activate the virtual environment and start the API:

```cmd
.venv\Scripts\activate
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

In a second CMD window, from the same project root:

```cmd
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

| Local endpoint | Purpose |
| :--- | :--- |
| [http://127.0.0.1:5173](http://127.0.0.1:5173) | Development workspace |
| [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) | Interactive API documentation |
| [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health) | Process health |
| [http://127.0.0.1:8000/api/v1/readiness](http://127.0.0.1:8000/api/v1/readiness) | Dependency readiness |

Sign in using an authorized account. To onboard users, administrators can issue invitations from the Users area; open self-service registration is not enabled.

### 4. Docker deployment (local)

Start Docker Desktop and Ollama. Stop the native backend and Vite with Ctrl+C in their respective windows. Activate the existing Python environment from the repository root.

For the **first deployment only**, after the database, model, knowledge store and administrator are ready:

```cmd
python -m api.deploy_local prepare
python -m api.deploy_local start
python -m api.deploy_local check
```

Open **[http://127.0.0.1:8080](http://127.0.0.1:8080)** after startup.

For an existing deployment after source changes, stop and refresh the source-only build context instead of preparing it again:

```cmd
python -m api.deploy_local stop
python -m api.deploy_local refresh
python -m api.deploy_local start
python -m api.deploy_local check
```

Use `python -m api.deploy_local status` or `python -m api.deploy_local logs` for diagnostics.

The deployment creates a separate private runtime directory under the Windows user profile. Its business database mount is read-only and its identity/report data does not synchronize with the native development environment. Preserve it and keep its backups private.

The included Docker configuration is **loopback-only**. It does not expose the application or Ollama to the public internet. See the [deployment guide](docs/product/m9_docker_deployment_acceptance.md) before changing infrastructure.

## Verification and validation

Recorded local release evidence through 1 January 2027:

| Check | Recorded result |
| :--- | :--- |
| Python automated regression | **357 passed** |
| Frontend automated regression | **66 passed** |
| Total automated tests | **423 passed** |
| Reference SQL benchmark | **20/20 passed** |
| Native API and frontend-proxy live gates | **14/14 passed** |
| Docker deployment smoke gates | **10/10 passed** |
| TypeScript production build | Passed |
| Frontend ESLint | Passed |

Re-run the consolidated checks from the activated project environment:

```cmd
python -m api.release_check --offline
```

With the native backend and frontend running:

```cmd
python -m api.release_check --smoke-only
```

For the containerized application:

```cmd
python -m api.deploy_local check
```

The benchmark measures the defined reference questions, not accuracy for every possible business question. HTTP smoke gates verify process/readiness, protected endpoint rejection and built SPA entry points; authenticated workflow, live AI response, MFA, export and browser acceptance require separate checks.

## API reference

Core implemented routes (all under `/api/v1`):

| Method | Route | Access / purpose |
| :--- | :--- | :--- |
| GET | `/health`, `/readiness` | Health and dependency status |
| GET | `/analytics/overview` | Authorized business dashboard |
| GET | `/analytics/explorer` | Authorized curated analytics |
| GET | `/analytics/dataset` | Authorized dataset information |
| POST | `/analyst/query` | Admin / Analyst text-to-SQL |
| GET, POST | `/reports` | User-owned report definitions |
| PATCH, DELETE | `/reports/{report_id}` | Owner-scoped report management |
| GET, POST | `/auth/methods`, `/auth/discover` | Sign-in options and domain discovery (GET methods, POST discover) |
| POST | `/auth/login`, `/auth/mfa/verify` | Authentication and MFA step-up |
| GET | `/auth/me` | Current authenticated identity |
| GET | `/auth/users`, `/auth/audit` | Administrator-only access |
| POST | `/auth/register` | Invitation-based registration |

Use the running native backend's Swagger documentation for request/response schemas and authentication requirements.

## Documentation

- [Design system](docs/product/design_system.md)
- [AI Analyst implementation and acceptance](docs/product/m3_analyst_acceptance.md)
- [Authentication and role-based access](docs/product/m4_auth_acceptance.md)
- [Business analytics, reports and dataset](docs/product/m5_m6_business_acceptance.md)
- [Enterprise-style sign-in and MFA](docs/product/m7_enterprise_portal_acceptance.md)
- [Invitation-only registration](docs/product/m7_invitation_portal_acceptance.md)
- [Security audit and release verification](docs/product/m8_security_release_acceptance.md)
- [Local Docker deployment](docs/product/m9_docker_deployment_acceptance.md)
- [Final login portal polish](docs/product/m13_login_polish_acceptance.md)

## Roadmap

The core v1.0 scope is implemented and locally validated. Remaining or optional work:

- Public HTTPS deployment, operational monitoring and external-access hardening.
- Dataset upload for matching Superstore schemas; mapping and switching for similar retail datasets.
- Real external SSO and passkey integration with configured identity providers.
- Broader data domains, tenant-aware access and additional AI evaluation.

## Author

**Sankarshan C N**  
M.Tech Data Science · Data Analytics Internship, Cynaris Solutions

Project: SQL Business Intelligence with Vanna AI

[GitHub repository](https://github.com/Sankarshancn-lab/vanna-ai-bi) · [GitHub profile](https://github.com/Sankarshancn-lab)

---
<div align="center">MetricLoom BI — business intelligence grounded in recorded data.</div>
