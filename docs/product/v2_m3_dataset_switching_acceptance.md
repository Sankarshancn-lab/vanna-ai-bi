# V2 M3 — Dataset-scoped analytics

## Scope

- Explicit optional `dataset_id` on GET /api/v1/analytics/overview and /explorer.
  Omission means original Superstore for legacy callers. All imported requests
  resolve a canonical UUID within the authenticated workspace's immutable library.
  Missing datasets return 404; invalid or duplicate IDs return 422. The API
  never accepts a caller-supplied filename and never falls back on invalid IDs.
  Original connections and imported connections are read-only; no schema migration.
- The workspace selector opens the selected dashboard and clears prior data
  filters, then sidebar navigation preserves the explicit dataset scope. URLs
  and report definitions retain dataset IDs. Opening an older saved report
  without an ID selects original Superstore. Reports remain private to their owner.
- Every executive KPI, trend, comparison, drill, Explorer ranking and filter
  uses the same explicitly scoped data source. Frontend checks the returned
  scope and remounts analytics on dataset switches to clear old snapshots.
  CSV and print outputs carry the dataset ID. The Dataset library can open
  the previewed dataset's dashboard. Saved reports display names if available.
- Imported amount columns are interpreted as USD, same as the existing app.
  Use only normalized USD data; no conversion or currency inference.
- AI Analyst is explicitly original-Superstore-only until M4, including when
  an imported business dataset is selected. No Vanna, SQL security, original
  data or identity database modifications. No dependency changes.
- Workspace scope is carried by the URL, not a mutable server/global dataset
  pointer. Different tabs and users can choose different datasets independently.
  An unscoped old/deep link intentionally opens the original dataset.

## Local acceptance

1. On feature/metricloom-v2, commit the verified M2 files. Run the M3 guarded
   installer with --dry-run, then normally. Run python -m api.release_check --offline.
2. Restart the main local deployment from updated source:
   python -m api.deploy_local stop ; refresh ; start ; check (four separate commands).
   Do not run prepare again. The independent ngrok demo remains on its previous image.
3. At http://127.0.0.1:8080, log in as administrator and switch via Workspace dataset
   to the imported sample. Expect 600.00 revenue, 70.00 profit, 11.67% margin,
   2 orders, 2 customers and 300.00 average order value. The sample has 3 lines.
   Select West and verify revenue 300.00. Check Explorer revenue totals and filters.
4. Switch again to a different import, then Original Superstore. Expect original
   2,297,200.86 revenue, 286,397.02 profit, 5,009 orders and 793 customers.
   Rapid changes must not display figures from the previous dataset as current.
5. Save a report on the imported dataset, switch to Superstore, open that report,
   and verify the original imported source ID in its link and correct totals.
   Check legacy report still opens original. Export a CSV and print; verify the
   dataset ID and filtered metrics. Test browser back/forward and two tabs.
6. An unknown UUID returns 404; malformed/duplicated dataset IDs return 422.
   Unauthenticated requests remain denied. Viewers may read imports but cannot
   upload; analyst still explicitly uses only original Superstore in M3.
7. Commit only after regression and authenticated browser acceptance.

## Pre-delivery evidence

- 74 frontend Node tests, TypeScript/Vite build, ESLint.
- Isolated real FastAPI authentication, SQLite original/importA/importB
  reconciliation, filter scope, invalid and unknown dataset rejection, report
  binding, and anonymous denial passed. All 29 isolated M2 mapping checks passed.
  Vanna runtime unavailable and stubbed for dataset-only checks.
- Full Windows regression, Docker rebuild, actual browser acceptance still required.
