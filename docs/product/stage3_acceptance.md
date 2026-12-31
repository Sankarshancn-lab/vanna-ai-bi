# MetricLoom BI — Stage 3 acceptance

Stage 3 extends the existing executive dashboard without replacing the API, database, Vanna AI, dependency versions, or AI Analyst route.

## Features and semantics

- Each monthly, regional and category card has independent Chart/Table and Revenue/Profit/Orders controls. Table headers sort numeric values numerically and months chronologically; sorting does not mutate charts. Selecting a table row still applies or clears the relevant filter.
- **Export CSV** at the top exports the fully filtered KPI totals and the filtered monthly, regional and category series. Values are unrounded API numbers, not formatted chart strings. The CSV records the effective dates and filter dimensions. Null values are blank, not zero. Distinct orders/customers are per group and must not be summed across groups.
- Each card's CSV exports the **displayed chart context**. A regional card omits its own region filter; a category card omits its own category filter; the trend card retains the original date range when a month is selected. Context CSV includes its actual filter scope, and follows the displayed sort order in Table mode. Both exports are disabled while results are loading or stale after an API error.
- Applied filter state is carried in the URL: dates, region, category, segment, month and calendar comparison. Unsaved form edits do not affect the URL. Browser Back/Forward and reload restore applied selection. Invalid links display an error and reset action instead of silently loading broader data.
- Copy link copies the current applied-filter URL, with a manual-copy fallback. A localhost link only works on a device with access to the relevant MetricLoom BI instance; it is not public deployment or saved report storage.
- Responsive toolbar and independently scrolling tables retain existing light/dark styles and keyboard controls.

## Run on Windows after installation

From `C:\Users\Asus\Vanna AI\frontend`:

```cmd
node --test tests/overview_logic.test.mjs tests/overview_stage3.test.mjs
npm run build
npm run lint
```

From the project root with `.venv` active:

```cmd
python -m pytest -q
python -m ruff check .
python -m pip check
git status --short
```

## Real-data browser acceptance

1. Reset. Confirm $2,297,200.86 revenue, $286,397.02 profit, 5,009 orders, 793 customers.
2. Click West regional bar; revenue $725,457.82 and all applicable regional bars remain. Click again to clear. Apply Technology and West together; confirm URL, chips and KPI scope. Test a separate segment.
3. In the monthly card, switch to Table. Sort Revenue ascending and descending, then Profit and Orders. Sort Month chronologically. Select Dec 2017 with all-history scope; revenue $83,829.32. Click again to clear. Switch back to Chart and toggle metrics.
4. In each card, select Table, sort, download CSV, and inspect the headers, values, row ordering, and scope. The card CSV intentionally retains contextual values, while the top Executive CSV uses all effective filters. Do not compare a contextual regional/category total to a selected KPI as if they had the same scope.
5. Apply several filters in sequence. Browser Back and Forward must restore the applied filter, form controls, and database-based KPIs. Reload a filtered URL. Click Copy link and open it in another tab on the same local instance. Reset must remove dashboard query parameters.
6. Click 2017 vs 2016. Confirm current Jan 1–Dec 30, 2017, previous Jan 1–Dec 30, 2016; both are matched calendar dates. Browser reload must preserve the comparison. Drill into a month and confirm the existing equal-day comparison behavior.
7. Stop the API after a successful load and click Refresh. Old results must remain labeled stale; both CSV exports and chart/table filter actions must be disabled. Restart and Retry. Test an unmatched dimension and invalid shared date such as `/?start_date=2017-02-30`. No made-up data.
8. At 360, 768 and 1440 CSS pixels, check both themes; table horizontal scrolling must stay within the card. Check keyboard filters, sort headers, table/chart controls, and page console.
9. Open AI Analyst, ask for total revenue, and reconcile with the database. Stage 3 does not change analyst behavior.

## Release conditions

Accept Stage 3 only after the provided source-based regression tests, production build, lint and the real-data browser checks pass on Windows. The archive did not include the real Superstore database, knowledge store, configuration or Ollama model; isolated fixture tests are not a substitute for end-to-end validation with the user's data. Authentication, saved reports and advanced AI Analyst remain separate milestones.

## Source-based verification performed before delivery

| Check | Result |
|---|---|
| Original Stage 2 frontend logic suite | 8/8 passed |
| New Stage 3 logic suite | 14/14 passed |
| Frontend TypeScript / production build with uploaded lockfile | Passed |
| ESLint | Passed |
| Headless Chromium against isolated records and the actual uploaded overview SQL calculation | 40 checks passed |
| Responsive document overflow at 360, 768, 1440 CSS px, both themes | Passed |
| Unexpected browser console / page errors | 0 |
| Installer dry-run, intended-path verification, idempotence, exact original rollback, conflict refusal, simulated mid-write failure | 6/6 passed |

The existing Windows audit reported 287 backend tests passed before Stage 3. No backend source was changed; the full backend suite must still be rerun locally. Browser fixture values were synthetic test records, never production data or hardcoded in the shipped dashboard.
