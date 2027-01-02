# V2 M2 — Confirmed dataset mapping and Excel import

M1 compatible CSV imports remain available at the existing API; the Dataset UI now
uses the M2 inspect/confirm wizard for CSV and XLSX. Original Superstore remains
the active analytics dataset. No v1.0 source branch or runtime data is replaced.

## Scope and contract

- Admin-only `POST /api/v1/analytics/datasets/inspect` with origin and CSRF checks,
  raw bounded CSV or XLSX body, CSV encoding in `X-Dataset-Encoding`.
  Returns source columns, sample-based types, at most five display-preview records,
  curated one-to-one suggestions, and a fingerprint bound to file bytes,
  format and encoding. Inspection does not persist a file or dataset.
- Admin-only `POST /api/v1/analytics/datasets/mapped` expects the same file,
  label (`X-Dataset-Name`), fingerprint (`X-Dataset-Fingerprint`) and a JSON
  mapping of every canonical field to a zero-based source-column index
  (`X-Dataset-Mapping`). Manual confirmation is required in the UI.
- Exact normalized header names take precedence over curated aliases; ambiguous
  matches are left blank. Type guesses are sample labels, not verification.
  All 21 canonical fields must map to distinct source columns; unrelated extra
  fields are ignored. All rows are validated against the M1 rules before
  atomic publication. Business data and missing values are never fabricated.
- 16 MiB upload, 128 source columns, 100,000 lines, 12 imports per catalog.
  XLSX must be a single visible worksheet with headers in the first row.
  Original values only: paste formulas as values, preserve leading-zero IDs as
  text, date cells must be date-only, no macro/linked/encrypted workbooks.
  ZIP/XML limits are 256 members, 64 MiB expanded total, 32 MiB per member;
  DTD/entity declarations, external relationships, formulas, cell errors and
  excessive worksheet coordinates are rejected. XLSX parsing never runs code
  or evaluates formulas. Legacy XLS files and multi-sheet selection are outside
  this release.
- Extra columns do not relax required semantics: Sales means recorded line
  revenue, profit is recorded line profit, discount is a fraction 0–1.
  Dates accept ISO and US month/day/year. No implicit currency conversion.
- Inspect/confirm outcomes are audited without payloads, headers, labels or
  sample data. The upload/inspect lock is shared with the prior M1 route.
  If connection is lost after confirmation, refresh the catalog before retrying.

## Excel dependencies

New exact pins only: openpyxl 3.1.5 and et-xmlfile 2.0.0. No existing core
dependency changes. Use the existing Python virtual environment:
```cmd
python -m pip install --no-deps openpyxl==3.1.5 et-xmlfile==2.0.0
python -m api.release_check --offline
```
Docker installs the same dependencies from the updated requirements manifests.

## Local acceptance

1. Commit M1 on `feature/metricloom-v2`. Run the guarded M2 installer dry run,
   install and verification above. No data migration or dependency upgrades
   other than the two explicit additions.
2. Stop Docker, refresh source, start, check; never re-run prepare for the
   existing private deployment. Stop native dev servers and keep Docker Desktop
   and Ollama running during the existing deployment workflow.
3. Admin Dataset > Import retail dataset: choose
   `docs/product/sample_mapped_retail_v2.csv`, name it Mapped Retail CSV,
   inspect. The 22 source columns include one extra Channel column. All 21 fields
   should be suggested; inspect preview, confirm semantics and import.
   Repeat with `sample_mapped_retail_v2.xlsx` under a different label.
4. Each synthetic import must show 3 lines, 2 orders, 2 customers, 2 products,
   Jan 1–5 2025 and five quality checks Pass. Underlying imported dataset totals
   are 600.00 revenue and 70.00 profit, verified in isolated SQL; dashboards
   still show the original Superstore totals until dataset switching is enabled.
5. Check Viewer cannot import, imported and original previews remain available,
   a missing required mapping disables confirmation, duplicate source choices
   are rejected, malformed file and workbook with formulas are rejected.
   Refresh before retrying an import whose outcome could not be confirmed.
6. M3 will introduce actual dataset selection and scope throughout the
   authenticated workspace. Optional-field analytics are deferred to M4.

## Pre-delivery evidence

- 71 frontend Node tests, TypeScript/Vite build and ESLint passed.
- 32 isolated M1 regression checks and 29 isolated M2 integration checks passed
  against real FastAPI auth, audit, SQLite and openpyxl parsing with test fixtures.
  The unavailable Vanna infrastructure was stubbed for this dataset-only smoke.
- Python regression tests are included. Full Windows regression, Docker build,
  actual database/live app, and authenticated browser acceptance remain required.
