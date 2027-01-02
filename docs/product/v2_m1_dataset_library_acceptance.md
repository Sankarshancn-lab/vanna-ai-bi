# V2 M1 — compatible CSV dataset library

This is the first delivery of multi-dataset support, not global dataset switching.
Original Superstore remains the active data source for Overview, Explorer, AI Analyst,
saved reports and their exports. Existing data, training and accounts are not changed.

## Contract

- `GET /api/v1/analytics/datasets`: authenticated workspace catalog, including the original.
- `GET /api/v1/analytics/datasets/{dataset_id}`: authenticated, read-only schema and measured quality preview of an imported dataset.
- `POST /api/v1/analytics/datasets`: admin only, trusted origin and CSRF required. Raw body
  `text/csv`, percent-encoded `X-Dataset-Name`, `X-Dataset-Encoding` (`utf-8-sig` default or `cp1252`).
  Returns 201 only after successful schema/data verification and atomic publication.
- Uploads have 16 MiB, 100,000 order lines, 12 imported datasets per identity store limits.
  The local deployment uses one worker and permits only one active upload (429 when busy). Imports are shared within the authenticated
  workspace (not private to the uploading admin); do not upload confidential data
  that other authorized workspace members must not see.
- Accepted headers are the exact 21 configured source headers, any order:
  Row ID, Order ID, Order Date, Ship Date, Ship Mode, Customer ID, Customer Name,
  Segment, Country, City, State, Postal Code, Region, Product ID, Category,
  Sub-Category, Product Name, Sales, Quantity, Discount, Profit.
- Dates: US month/day/year or ISO YYYY-MM-DD, normalized into ISO. IDs and quantity
  must be positive integral values; sales positive, discount 0–1, profit finite.
  Preserve text and postal-code leading zeros. Reject missing, blank, control
  characters, invalid date sequences, duplicate row IDs, inconsistent order-level
  data, nonfinite/oversized numeric values, and wrong record widths. Text field
  max 2,048 characters, numeric magnitudes capped at 1e12, quantity max 1e9,
  row IDs max JS-safe integer. No data rows are included in validation error text.
- Uploads write separate UUID-named SQLite files beside the private identity DB
  under `<identity stem>.datasets`. A failed import does not publish a dataset.
  No user-supplied name or filename is used as a filesystem path. The original
  business DB and existing Vanna store are never written or rebuilt.
- Catalog contains immutable imports; rename/delete/replacement and flexible
  column mapping/Excel are separate future work. An interrupted upload may have
  committed if the network dropped after server success; refresh the catalog before retrying.
  Disk quota is bounded by file/row/count caps, but monitor free storage.

## Install and acceptance

1. On branch `feature/metricloom-v2`, first run the installer with `--dry-run`, then install. Keep the source backup.
2. From the project root, run `python -m pytest -q`.
   From frontend: `node --test tests/*.test.mjs`, `npm run build`, `npm run lint`.
3. For the already prepared Docker deployment, stop the app using
   `python -m api.deploy_local stop`; stop native servers if running.
   Run `python -m api.deploy_local refresh` (only stages source, retains previous
   build; does not replace private runtime data, policy, identities, reports,
   corpus or cache). Run `python -m api.deploy_local start`, wait for startup,
   then `python -m api.deploy_local check`.
   **Do not run prepare again or delete the existing deployment folder.**
4. Sign in as admin at http://127.0.0.1:8080. Dataset > Validate & import:
   choose `docs/product/sample_retail_v2.csv` (synthetic, no real customer data), UTF-8, and label Demo Retail 2025. Expected preview: 3 lines, 2 orders, 2 customers, 2 products, Jan 1–5 2025 and all five checks Pass. Confirm preview
   row counts, date bounds and quality checks. Refresh catalog and sign out/in;
   import remains present. Check malformed CSV rejection and Viewer cannot import.
5. Return to Overview: all-history Superstore values must still be unchanged
   (9,994 lines; revenue $2,297,200.86; net profit $286,397.02; 5,009 orders).
   If local native servers are used instead, their separate identity store has a
   separate dataset catalog; do not assume native and Docker catalogs synchronize.

## Next

V2 M2–M3: explicit selected dataset per request, server-safe dataset resolution, scope
filtering of Overview/Explorer, analyst query database and history isolation,
dataset context in saved reports and shareable links, and currency/domain checks.
V2 M2: similar retail CSV/Excel header mapping and validation of mapped metrics,
with an explicit confirmation step before activation.

## Scope and deployment isolation

The imported SQLite files live next to the workspace identity database, not inside
the Git repository. Docker and native development use separate catalogs. The
original Superstore remains active for all analytics. This milestone does not
provide Excel upload, semantic column mapping, global dataset switching, or a
public deployment. No dependency upgrades or runtime migrations are needed.

Backup the private dataset library folder along with the existing identity state;
do not upload these databases to Git. Stop the app before backing up.

## Pre-delivery verification

- 68 frontend Node tests, TypeScript production build and ESLint passed on the
  reconstructed v1.0 source with this patch.
- 32 isolated integration checks passed against actual FastAPI authentication,
  dataset import, SQLite preview and audit routes. The unavailable Vanna
  infrastructure was stubbed for these dataset checks; it was not exercised.
- Python regression cases are included. The complete Windows pytest suite,
  actual existing database, Docker runtime and authenticated browser acceptance
  still require local verification. Do not claim complete v2.0 acceptance.
