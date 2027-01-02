<div align="center">

<img src="frontend/src/assets/metricloom-icon.png" alt="MetricLoom BI logo" width="88" />

# MetricLoom BI

**AI-powered retail business intelligence, forecasting and natural-language analytics**

V2 · Vanna AI · React · FastAPI · SQLite · Docker

[Features](#features) · [Architecture](#architecture) · [Getting started](#getting-started) · [Verified results](#verified-results) · [Release notes](docs/product/v2_release_notes.md)

</div>

> **Release status (2 January 2027):** V2 local release candidate, with automated Windows release gates, Docker smoke gates, predictive acceptance and live model benchmark passed. Final authenticated acceptance, GitHub V2 publication and permanent HTTPS hosting are pending. The V2 milestone label is distinct from the existing API version; this documentation update does not change runtime version metadata.

## Overview

MetricLoom BI turns recorded retail transactions into interactive dashboards, curated business analyses, natural-language SQL queries and statistical forecasts. The project was built as the standalone **SQL Business Intelligence with Vanna AI** internship project at Cynaris Solutions.

V2 extends the original Superstore workspace with validated CSV/XLSX mapping, multiple dataset imports, dataset-aware analytics, predictive modelling and improved workspace navigation. It is a local-first application, not an unrestricted general-purpose data platform.

**Design principle:** the AI generates SQL; the database calculates the answer. Forecasts are separately labelled statistical estimates, never presented as recorded actuals.

## Features

| Module | Capabilities |
| :--- | :--- |
| **Dataset library** | Admin-only CSV/XLSX import, header matching and alias suggestions, manual 21-field mapping, preview, validation and immutable SQLite storage. |
| **Dataset-aware workspace** | Select the original or an imported dataset; carry its scope through the dashboard, Explorer, AI Analyst and Predictive Analytics. |
| **Executive overview** | Revenue, profit, margin, orders, customers, average order value, time-series charts, filters and drill-downs. |
| **Business Explorer** | Sales, product, customer, regional, profitability and shipping analytics, configurable grouping, ranking, loss filters and tables. |
| **AI Analyst** | Ask questions in plain English, inspect generated SQLite SQL, execute validated read-only queries, display rows/charts and export CSV. |
| **Predictive Analytics** | Forecast monthly revenue, units and profit; compare seasonal naïve, ETS and ARIMA models; backtest, visualize uncertainty and screen monthly anomalies. |
| **Saved reports** | Private report definitions with saved dataset scope; open against current recorded data, search, rename, delete, CSV export and executive print layouts. |
| **Identity and security** | Role-based access, administrator-controlled invitations, TOTP MFA, recovery codes, trusted devices, session revocation and security audit events. |
| **Workspace experience** | Responsive navigation, persistent collapsible sidebar, theme preferences, dataset selector, loading/error/retry feedback and accessible table regions. |
| **Deployment** | Native development and a single-origin local Docker application with isolated runtime snapshots. |

### Dataset compatibility

The canonical schema is a retail order-line table, `order_items`, with 21 business fields. An authorized administrator can upload an original-schema CSV or inspect and confirm a mapping from different column names in CSV/XLSX. All required fields must be present and their meanings must be correct; unused extra source columns are ignored.

- Up to **16 MiB** per upload, **100,000** order lines, **128** source columns and **12** imported datasets per workspace, plus the original dataset.
- XLSX supports one visible worksheet and stored values, not formula evaluation, macros, external links or legacy XLS.
- Sales denotes recorded line revenue; profit is recorded line profit; discount is a fraction from zero to one. No currency conversion or missing-value fabrication.
- Import publication is atomic; invalid inputs or unknown dataset IDs do not silently fall back to Original Superstore.
- Imported datasets are shared with authorized workspace users, not isolated per user or tenant. Each user owns their own saved reports.

The repository includes synthetic [CSV](docs/product/sample_mapped_retail_v2.csv) and [Excel](docs/product/sample_mapped_retail_v2.xlsx) mapping examples. Neither replaces the authorized original dataset required to initialize the reference workspace.

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript workspace"] --> API["FastAPI REST API"]
    API --> AUTH["Authentication, RBAC, CSRF and audit"]
    AUTH --> ID[("Private identity, audit and reports")]
    API --> IMPORT["CSV/XLSX validation and confirmed mapping"]
    IMPORT --> LIB[("Immutable imported SQLite databases")]
    API --> CURATED["Curated BI and reports"]
    API --> FORECAST["Statistical forecasts and anomaly detection"]
    API --> QUERY["Vanna AI query service"]
    QUERY --> VECTOR[("ChromaDB schema and SQL knowledge")]
    QUERY --> LLM["Local Ollama · Qwen2.5-Coder 3B"]
    QUERY --> GUARD["SQLGlot policy and read-only execution"]
    GUARD --> SCOPE["Explicit dataset resolution"]
    CURATED --> SCOPE
    FORECAST --> SCOPE
    SCOPE --> ORIGINAL[("Original Superstore · SQLite")]
    SCOPE --> LIB
```

### Natural-language query workflow

1. An authenticated admin or analyst submits a question with a dataset ID.
2. Vanna retrieves schema documentation and training examples from its fingerprinted ChromaDB store. Imported datasets use the same canonical schema with selected dataset context.
3. Local Ollama generates candidate SQLite SQL using `qwen2.5-coder:3b`.
4. SQL policy checks the statement, allowed objects/functions and read-only constraints.
5. SQLite calculates the result using only the selected database.
6. The API returns SQL, result rows, truncation information and observed timings for charts, tables and exports.

Example questions:

- What is the total revenue and net profit?
- Show monthly revenue trends.
- Which five products generated the most revenue?
- Which product subcategories generated an overall loss?
- What is the profit margin percentage for each region?

### Forecasting and anomaly detection

Forecasts are calculated directly from monthly SQLite aggregates using statsmodels and scikit-learn, independently of the LLM. The module requires a contiguous history of at least 24 eligible months and supports a 1–12 month forecast horizon. Partial boundary months and gaps are not treated as zero sales. The latest six eligible months form the chronological holdout.

Seasonal naïve, ETS and ARIMA(0,1,1) are compared with MAE, RMSE and MAPE where defined. The successful model with the lowest holdout MAE is refitted to eligible history. These are model-selection scores, not independent final-test scores. The displayed forecast bands are heuristic backtest-error bands, not calibrated confidence intervals. Monthly year-over-year changes are screened using robust MAD and Isolation Forest; flags are review signals, not proof of fraud or cause.

## Technology stack

| Layer | Technologies |
| :--- | :--- |
| Frontend | React, TypeScript, Vite, Recharts, Lucide, TanStack Query, CSS |
| Backend | Python 3.11, FastAPI, Pydantic, Uvicorn |
| AI and retrieval | Vanna AI 0.7.9, Ollama, Qwen2.5-Coder 3B, ChromaDB |
| Data and SQL | Pandas, NumPy, SQLite, SQLGlot, openpyxl |
| Predictive modelling | statsmodels, scikit-learn, SciPy |
| Verification | Pytest, Node.js test runner, ESLint, TypeScript compiler |
| Local deployment | Docker Desktop, Docker Compose, multi-stage build |

## Verified results

Recorded Windows evidence through **2 January 2027**, before this documentation-only update. Reference metrics apply to the original full-history dataset.

| Original Superstore metric | Reference value |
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

Values are in USD for the reference dataset. Filters recalculate results; distinct counts are not additive across groups. See the [database integrity report](reports/database_integrity_report.json) for the original reconciliation evidence.

### Live AI benchmark

| Dataset | Generated | Executed | Numerically accurate | Policy rejected | Mean successful total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Original Superstore | 15/15 | 15/15 | 15/15 | 0 | 0.915 s |
| Imported three-row sample | 15/15 | 15/15 | 15/15 | 0 | 0.801 s |
| **Combined** | **30/30** | **30/30** | **30/30** | **0** | **0.858 s** |

The defined 30-case suite compares actual Vanna/Ollama responses against independently executed reference SQL. It does not establish universal SQL accuracy, safety of arbitrary prompts, production load capacity or latency on other hardware.

### Predictive acceptance

Original Superstore: 46 eligible observed months, model acceptance and actual-total reconciliation passed; six-month forecasts were generated. ETS was selected based on the lowest holdout MAE for all three metrics.

| Metric | Selected model | MAE | RMSE | MAPE | Flagged months |
| :--- | :--- | ---: | ---: | ---: | ---: |
| Revenue | ETS | 16,319.52 | 20,061.01 | 21.49% | 12 |
| Units | ETS | 152.34 | 190.19 | 11.05% | 11 |
| Profit | ETS | 2,072.02 | 2,475.25 | 23.66% | 11 |

The imported three-row sample correctly returned insufficient history, with no forecast or anomaly classification fabricated. These results are specific to the evaluated dataset and holdout.

### Release and deployment gates

| Check | Result |
| :--- | :--- |
| Windows offline release gates | **7/7 passed** |
| Full Python regression | Passed (final individual test total not recorded here) |
| Frontend regression | Passed; 85 logic tests verified in M6/M7 candidate checks |
| Production frontend build and lint | Passed |
| Local Docker deployment smoke gates | **21/21 passed** (12 API checks + 9 SPA routes) |
| Predictive dependency closure and model acceptance | Passed in the chained Windows verification command |
| Final authenticated browser/MFA/export acceptance | Pending confirmation |
| Permanent cloud hosting | Not provisioned |

See the [M7 acceptance record](docs/product/v2_m7_release_acceptance.md) and [V2 release notes](docs/product/v2_release_notes.md). Test suite results, smoke checks, predictive backtests and live model benchmarks measure different things.

## Security and access control

| Permission | Admin | Analyst | Viewer |
| :--- | :---: | :---: | :---: |
| Overview, Explorer, Predictive and dataset previews | Yes | Yes | Yes |
| Own saved reports and available exports | Yes | Yes | Yes |
| Natural-language AI Analyst | Yes | Yes | No |
| Inspect/map/import datasets | Yes | No | No |
| User administration, invitations and audit access | Yes | No | No |

Backend permissions are enforced independently of frontend navigation. Controls include salted PBKDF2 password hashing, login throttling, HttpOnly session cookies, origin/CSRF checks, invitation-only onboarding, TOTP MFA, read-only database access, parameter/ID validation, privacy-conscious audit records and spreadsheet formula protection in CSV exports.

AI queries are bounded by a 500-character question, 10,000-byte SQL statement, 1,000 returned rows and a five-second database execution deadline. This deadline concerns SQL execution, not model generation. External identity provider options and passkeys are unconfigured, not functioning SSO integrations. These controls reduce risk; no formal security certification or internet-facing readiness is claimed.

## Getting started

### Prerequisites

- Windows CMD, Python 3.11.9, Node.js 24 and npm.
- Git, local Ollama and the `qwen2.5-coder:3b` model.
- Authorized original Superstore CSV or a previously validated database and matching Vanna store.
- Docker Desktop in Linux-container mode for container deployment.

A clone does **not** include the private runtime data, identities, credentials, MFA keys or trained ChromaDB store. Do not commit or upload those files.

### 1. Install the locked environment

For a fresh checkout:

```cmd
git clone https://github.com/Sankarshancn-lab/vanna-ai-bi.git
cd vanna-ai-bi
git switch feature/metricloom-v2
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-api.txt -c requirements-lock.txt
cd frontend
npm ci
cd ..
```

Use the V2 branch after it is published or an authorized V2 checkout/archive. Ensure `python --version` reports Python 3.11 before creating the environment. For an initialized checkout, retain the existing environment and packages.

### 2. Prepare the reference workspace

Start Ollama and verify the model:

```cmd
ollama list
```

If missing, run `ollama pull qwen2.5-coder:3b`. For a **fresh** runtime, place the authorized original file at `data\raw\Sample - Superstore.csv` (see `config/settings.py`), then run:

```cmd
python -m scripts.run_validation && python -m scripts.run_preprocessing && python -m scripts.build_database && python -m scripts.train_vanna
```

The pipeline validates and normalizes the CSV, builds `database/superstore.db` and prepares a fingerprinted knowledge store. Do not rerun it over an existing runtime merely to update source files. Review each report and investigate failures.

Create the first administrator **only for a fresh identity store** using the prompted password:

```cmd
python -m api.auth_bootstrap --username admin --name "Workspace Administrator"
python -m api.auth_key_init
```

Preserve and privately back up existing identity files and the matching MFA key. Never replace an unavailable key for enrolled accounts with a new one.

### 3. Run locally

Backend, from the project root:

```cmd
.venv\Scripts\activate
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

In a second CMD window from the same root:

```cmd
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Native Swagger: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Sign in with an authorized account.

To test import and switching, open Dataset Library as an admin, inspect a synthetic sample, review and confirm mapping, import it and open its dashboard. The sample contains three order lines, two orders, two customers, 600 revenue and 70 profit. Switch back to Original Superstore; the workspace should display its distinct metrics.

### 4. Docker deployment (local only)

Start Docker Desktop and Ollama. Stop native backend/frontend processes. For a **new** prepared deployment only:

```cmd
python -m api.deploy_local prepare && python -m api.deploy_local start
```

After startup:

```cmd
python -m api.deploy_local check
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Expect 21/21 gates once dependencies are ready.

For an **existing** deployment, refresh the build context without overwriting private state:

```cmd
python -m api.deploy_local stop && python -m api.deploy_local refresh && python -m api.deploy_local start
```

The private deployment root under the user profile contains a separate runtime snapshot. Fresh preparation preserves published imported dataset UUIDs and report bindings; refresh changes only the build context, not datasets, identities or reports. Native and Docker data do not synchronize. Keep the runtime directory and backup copies private. Use `python -m api.deploy_local status` or `logs` for diagnostics.

The Compose configuration exposes only loopback HTTP and uses the host Ollama service. Do not publish it directly to the internet. See the [local deployment guide](docs/product/m9_docker_deployment_acceptance.md) and latest [M7 acceptance](docs/product/v2_m7_release_acceptance.md).

## Reproduce verification

From the activated project root:

```cmd
python -m scripts.verify_predictive_dependencies && python -m api.release_check --offline && python -m scripts.verify_predictive
python -m scripts.evaluate_dataset_analyst
```

The live benchmark requires the original database, matching trained store and running Ollama. With native frontend and API running, `python -m api.release_check --smoke-only` checks both origins; if using Docker instead, run `python -m api.deploy_local check`. Complete authenticated login/invitation/MFA, role checks, actual results, dataset switching, responsive UI, saved reports and exports separately.

## Repository structure

```text
vanna-ai-bi/
├── api/                 # Auth, dataset library/mapping, BI, Analyst, predictive, deployment
├── src/                 # Data processing, query service, SQL policy, forecasts
├── frontend/            # React workspace and frontend tests
├── tests/               # Python and API regression tests
├── training/            # Schema documentation and trusted training examples
├── evaluation/          # Reference SQL evaluation questions
├── database/            # Schema (runtime database is excluded)
├── reports/             # Recorded historical validation reports
├── docs/product/        # Acceptance evidence, examples, guides
├── requirements*.txt    # Python dependency manifests/lock
├── Dockerfile.metricloom
└── compose.metricloom.yaml
```

## API reference

Endpoints below are under `/api/v1`. Dataset-scoped analytics use `dataset_id`; Analyst takes it in the JSON body.

| Method | Route | Purpose |
| :--- | :--- | :--- |
| GET | `/health`, `/readiness` | Process and dependency status |
| GET | `/analytics/overview`, `/analytics/explorer` | Dataset-aware BI |
| GET | `/analytics/predictive` | Selected dataset forecast/anomaly analysis |
| GET | `/analytics/dataset` | Original dataset metadata |
| GET | `/analytics/datasets`, `/analytics/datasets/{dataset_id}` | Catalog and imported dataset preview |
| POST | `/analytics/datasets` | Admin original-schema CSV import |
| POST | `/analytics/datasets/inspect`, `/analytics/datasets/mapped` | Admin CSV/XLSX inspection and confirmed import |
| POST | `/analyst/query` | Admin/analyst text-to-SQL |
| GET, POST | `/reports` | Private report list and creation |
| PATCH, DELETE | `/reports/{report_id}` | Owner-scoped report management |
| GET | `/auth/methods`, `/auth/me` | Sign-in methods and current identity |
| POST | `/auth/login`, `/auth/mfa/verify`, `/auth/logout` | Authentication lifecycle |
| GET | `/auth/users`, `/auth/audit` | Admin users and audit |
| POST | `/auth/register` | Invitation-based registration |

Use the native FastAPI Swagger page for full request and response contracts.

## Documentation and roadmap

| Milestone | Implementation / evidence |
| :--- | :--- |
| M1 – Compatible CSV import | [Dataset library](docs/product/v2_m1_dataset_library_acceptance.md) |
| M2 – Mapping and XLSX | [Mapping acceptance](docs/product/v2_m2_mapping_acceptance.md) |
| M3 – Dataset switching | [Scope acceptance](docs/product/v2_m3_dataset_switching_acceptance.md) |
| M4 – Dataset-aware AI Analyst | [AI acceptance](docs/product/v2_m4_dataset_analyst_acceptance.md) |
| M5 – Predictive analytics | [Predictive acceptance](docs/product/v2_m5_predictive_analytics_acceptance.md) |
| M6 – Workspace refinement | [UI acceptance](docs/product/v2_m6_ui_acceptance.md) |
| M7 – Local hardening | [Release acceptance](docs/product/v2_m7_release_acceptance.md) |

Additional references: [design system](docs/product/design_system.md), [authentication](docs/product/m4_auth_acceptance.md), [security and audit](docs/product/m8_security_release_acceptance.md), [release notes](docs/product/v2_release_notes.md).

V2 local functionality is implemented; final manual acceptance and publication remain pending. The original M7 permanent cloud deployment is outstanding. Future work includes HTTPS hosting with secure cookies, persistent private storage, operational monitoring and backup/restore; broader schema support beyond retail; external SSO; and tenant-aware data access. Do not treat these as implemented.

## Author

**Sankarshan C N**  
M.Tech Data Science · Data Analyst Internship, Cynaris Solutions

Project: SQL Business Intelligence with Vanna AI

[GitHub repository](https://github.com/Sankarshancn-lab/vanna-ai-bi) · [GitHub profile](https://github.com/Sankarshancn-lab)
