# MetricLoom BI — M5 business analytics and M6 live saved reports

## Business analytics

Business Explorer provides Sales, Profitability, Customers, Products, Regions, and Shipping & Operations modules using a shared implementation. Each has appropriate KPI cards and a default ranking. Change the group (month, region, state, category, subcategory, segment, customer ID, product ID, ship mode), metric, rank direction, 5–100 group limit, date range, region, category, segment and optional net-loss-only group filter. The applied settings are reflected in the URL. The rank chart displays the first 12 returned groups; scatter displays all returned groups, revenue versus profit, with negative-profit points marked. The exact returned rows and scope are available in the table and CSV; truncation is always explicit.

- Calculations run deterministic, allowlisted SQL with bound filter values using the existing read-only connection and a consistent snapshot. No model call and no user-generated SQL in this module.
- Distinct orders and customers are not additive across groups. Sales means stored line revenue, never sales times quantity. Product ID is the grouping key; the alphabetically first recorded product name is used as a label. Customer grouping uses ID, not names.
- Shipping lead time = average of ship date minus order date across order lines; discount = unweighted average line discount in percent. These are not order-weighted or revenue-weighted measures.
- Net-loss groups have negative aggregate profit, not merely a negative order line. The KPI scope includes all matching order lines; the ranking may contain fewer groups because of loss filtering or the limit. Zero-revenue margin and unavailable averages are null, not zero. Revenue share uses full filtered revenue when meaningful.
- Viewer may use curated read-only analytics and dataset metadata; AI Analyst and administration retain the existing role restrictions. No tenant or row-level data separation is implied.

## Reporting and dataset management

Use Save report on Overview or Business Explorer after results load. The report saves a typed, validated *definition*: the applied selection and ranking settings, not client-calculated business data, arbitrary SQL, an external URL, or a frozen result snapshot. Opening a saved report restores the view and re-queries recorded data. Each account has up to 100 private definitions; create, list, rename and delete require the proper session, owner scope and CSRF checks for mutations. Even an Admin cannot access another person's saved definitions through the report API. Report storage is a separate SQLite file beside the identity store (default `%USERPROFILE%\.metricloom-bi\auth.reports.sqlite3`); do not commit it. Source rollback does not delete saved reports. Back up the private file separately as needed.

Export CSV preserves exact returned data and rank order, includes applied scope and row-limit metadata, and neutralizes text spreadsheet formulas. Executive Overview's Print report uses a printable, fully-filtered KPI and monthly/region/category table layout; use the browser's PDF destination to save a fixed report. Print is disabled while data is unavailable or stale. The existing Analyst history remains authenticated-session/tab scoped; durable automatic query-result history, scheduled reports, arbitrary dataset upload and frozen server-side result snapshots are not included. Export important results to preserve them.

Dataset information shows measured counts, recorded dates, SQLite fields/types/required/primary-key metadata and indexes plus five actual SQL quality measurements: rows with nulls, duplicate non-null row IDs, invalid ship/date sequence, nonpositive/missing quantity, and invalid/missing discount. No raw customer names, file path or external data is exposed. These are focused checks, not a full data-quality certification. The existing original schema and data are unchanged.

## Windows installation and consolidated gate

Stop the backend with Ctrl+C in its actual server window; keep Ollama running. Run the guarded installer from the project root with the existing virtual environment. Dry run first, then install. The M3/M4 commit baseline is required.

```cmd
cd /d "C:\Users\Asus\Vanna AI"
python -m pytest -q
python -m ruff check .
python -m pip check
cd frontend
node --test tests/overview_logic.test.mjs tests/overview_stage3.test.mjs tests/analyst_logic.test.mjs tests/auth_logic.test.mjs tests/business_logic.test.mjs
npm run build
npm run lint
cd ..
git status --short --untracked-files=all
```

Expected with unchanged baseline: **324 Python tests**, **53 frontend tests**. No new dependency versions. Restart updated FastAPI backend on port 8000; if Vite is already running it should refresh, otherwise start port 5173. Do not run multiple backend servers on port 8000.

## Consolidated real-data acceptance

1. Sign in as Admin from the normal frontend URL. Overview must match $2,297,200.86 revenue, $286,397.02 profit, 5,009 orders, 793 customers. Test a filtered overview, Save report and Print report; inspect the print preview or save to PDF. Open the saved definition and confirm the applied scope. Rename and delete it afterward if no longer needed.
2. In Explorer all-history Sales use Revenue metric; total revenue $2,297,200.86; in Profitability with Subcategory/Profit/Lowest and Net-loss groups only, the three aggregate loss groups are Tables -$17,725.48, Bookcases -$3,472.56, Supplies -$1,189.10. Verify filtered results and exact CSV. The full-scope negative line profit is -$156,131.29, not the sum of the three net-loss groups.
3. Switch Customers, Products, Regions, Shipping & Operations. Product dataset total unique products 1,862; all-history units 37,873; Regional module grouped by Region yields West $725,457.82 revenue. Verify means are explicitly line-weighted, ranking controls and scatter.
4. Dataset metadata: 9,994 rows, 21 fields, 5,009 distinct orders, 793 customers, 1,862 products; record actual index count and measured quality checks. Do not override a nonzero finding.
5. Save an Explorer report with filters. Reopen after signing out and signing in as the same account; ensure the settings persist. A different account must not see the definition. Viewer may see curated Explorer/Dataset, not Analyst or Users. This uses real session enforcement.
6. Complete deferred M2/M4 smoke tests in the final integrated acceptance: browser Back/Forward and sorting in Overview, live query as Analyst, account revocation while signed in, theme and mobile layout.
7. Check desktop/mobile, both themes, empty/error states, and browser console. Keep the installer source backup. Commit only reviewed source and docs, never either identity/report DB or credentials.

## Pre-delivery evidence

| Check | Result |
|---|---|
| Frontend automated tests (existing 46 + 7 new) | 53 passed |
| TypeScript production build / ESLint | Passed |
| Targeted isolated Python API regression and analytics tests (40 existing + 25 new) | 65 passed |
| Ruff on changed Python files | Passed |
| Actual Chromium + FastAPI + temporary identity/report DB + fixture business DB | Six modules, scoped ranking and scatter, CSV download, report create/rename/reopen/delete, persistence after fresh login, private ownership and Viewer access passed |
| Print preview/PDF fixture rendering | Passed; extracted text contains filtered KPI and report scope |
| Dataset metadata and five measured checks | Passed on independently known fixture records |
| Explorer responsiveness, 360/768/1440 widths | Passed; zero unexpected page errors |

The actual Windows archive excludes private config, business DB, model and corpus. The external validation environment used isolated synthetic business records and real SQLite calculations, never production values. The full Windows test run is mandatory; live data reconciliation and final integrated smoke checks remain local acceptance.
