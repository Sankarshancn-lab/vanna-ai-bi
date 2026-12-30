# MetricLoom BI — Stage 2 acceptance

This milestone extends the existing Executive Overview. It does not change the FastAPI contract, database, trained model, dependencies, AI Analyst, or existing automated tests.

## Architecture
- `src/features/overview/types.ts`: typed data and selection contract.
- `analytics.ts`: dashboard response validation, date logic, comparisons, deduplicated contextual API requests.
- `useOverviewData.ts`: cancellation, loading, stale results and error state.
- `OverviewCharts.tsx`: chart interactions, metric selectors, accessible detail tables, tooltips.
- `pages/Overview.tsx`: filters, dashboard state, KPIs.
- `tests/overview_logic.test.mjs`: Node built-in test runner, no added dependency.

## Verification
From frontend:
```cmd
node --test tests/overview_logic.test.mjs
npm run build
npm run lint
```
From project root:
```cmd
python -m pytest -q
python -m ruff check .
python -m pip check
```

## Live acceptance
1. All history: revenue $2,297,200.86, profit $286,397.02, orders 5,009.
2. Click West region (or its button): revenue $725,457.82; all four regional bars remain visible. West is selected and marked in the buttons/table.
3. Click West again: all-history metrics recover. Select a category while West is active: both filters apply, each chart retains the other dimensions, and the selected chip can be removed.
4. Select December 2017 from the monthly chart/table while all history is active: date header is Dec 1–30, 2017; revenue $83,829.32. Other months remain visible in the trend chart. Click the same month again or remove its chip to restore the original range.
5. Switch Revenue / Profit / Orders independently on each chart. Orders are distinct per displayed group, not additive across groups. Revenue-share tooltip uses the displayed context total, never sum of distinct orders.
6. Click 2017 vs 2016: current Jan 1–Dec 30, 2017, prior Jan 1–Dec 30, 2016 (dataset ends Dec 30). These are matching calendar dates, not identical day counts; leap-year 2016 includes Feb 29. Profit margin changes use percentage points. Negative or zero prior percentage baselines are marked unavailable; no matching orders in either period disables comparison.
7. Refresh or change a filter: old data stays visible, explicitly labeled as previously loaded, with interaction disabled during fetch. Stop backend, refresh: previous results remain, error and Retry visible; restart backend then Retry.
8. Navigate to AI Analyst and ask total revenue; answer must still match. Check 360, 768, 1440 CSS pixel widths, dark/light, keyboard-only chart filtering via buttons/table, sticky filter behaviour, console errors.
9. Do not advance until compilation/lint and real API checks are green. If unexpected source changes are detected, installer exits without writing. Backups are in the path printed at installation.

## Deliberately deferred
Stage 3 implements chart/table switching, sortable tables, CSV exports and URL/back-button state. Authentication and role-based authorization remain separate milestones. The historical year comparison is specifically 2017 vs 2016, not a claim about the current calendar year.
