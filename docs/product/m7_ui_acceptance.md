# M7 — Brand, appearance and accessible workspace

## Changes

- The approved MetricLoom monogram is a local PNG reused for the sidebar, login/session-checking card and browser favicon. Live brand text stays legible in both themes. No remote assets or fonts are required.
- The improved slate/indigo tokens preserve the established visual identity. Dark remains the default, with the existing `si-theme` preference key retained. Native inputs, selects, scrollbars and date indicators now use the correct colour scheme. Blocked preference storage does not prevent theme switching.
- A sticky desktop sidebar with a collapse control becomes a labeled, collapsible navigation section at widths up to 820px. Navigation still reflects server-validated user roles. The mobile section closes on selection or Escape and supports keyboard focus return. A skip link targets workspace content.
- Uniform cards, chart colors, visible focus rings, readable active states and improved narrow-screen spacing. The report print stylesheet continues to hide workspace controls.
- No analytics, business data, report storage, login/session logic, SQL safety, service endpoints, Python packages or npm dependencies changed.

## Local Windows acceptance

From the project root with the existing virtual environment:

```cmd
cd frontend
node --test tests/overview_logic.test.mjs tests/overview_stage3.test.mjs tests/analyst_logic.test.mjs tests/auth_logic.test.mjs tests/business_logic.test.mjs tests/appearance_logic.test.mjs
npm run build
npm run lint
cd ..
git status --short --untracked-files=all
```

Expected: **56 frontend tests**, successful production build and clean lint. The earlier 324 Python tests remain the expected full backend regression count; repeat the full backend regression at M8.

1. Open the frontend, refresh if needed, and sign in. Confirm the brand on login and sidebar and the browser tab favicon.
2. Toggle the theme, reload, and verify that the preference persists. Check date inputs, charts and text in both modes.
3. Collapse and expand desktop navigation; open each permitted page. Verify Viewer and Analyst role restrictions are unchanged.
4. Use a narrow browser or DevTools at 360px and 768px. Open the mobile menu, navigate and check that it closes; keyboard Escape closes it and restores focus. Verify no whole-page horizontal scrolling. Wide tables may scroll within their own panel.
5. Test saved report navigation, CSV export, and print preview. Ensure the printed report shows the applied scope and numbers, not workspace chrome.

## Pre-delivery validation

- Node logic tests: 56 passed (53 existing plus 3 new preference tests); production Vite / TypeScript build and ESLint passed.
- Chromium with real FastAPI, isolated SQLite business and identity/report stores, and fixture data: login, favicon load, theme reload, sidebar collapse, all seven admin routes in both themes at widths 320/360/768/1440 without page overflow, mobile Escape/focus, Viewer access and report ownership, all six Explorer modules, exact CSV, save/reopen/rename/delete after login, dataset quality and executive print/PDF passed. Zero uncaught JavaScript page errors.
- Dark and light desktop dashboard, login and mobile navigation were visually inspected with synthetic figures.
- Real Windows dataset, local Ollama-generated SQL, production deployment, full accessibility audit and final regression remain local acceptance/M8/M9. These checks are not a WCAG certification.
- PNG asset is the original supplied monogram; it is neither an SVG nor a separately sized multi-resolution icon. Asset optimization can be revisited at final performance QA.

## M7 login artwork addendum

A locally stored, original woven-data wallpaper is used on the sign-in and session-checking screens. The generated 1672×941 PNG was encoded as WebP at the same dimensions (138,420 bytes approximately); it is bundled by Vite with no network dependency. The actual login card is opaque and theme-aware. A solid background remains when the asset fails, and forced-colors mode suppresses the decorative image. No background is applied to the authenticated workspace.

Additional validation: 56 existing frontend tests passed; build and lint passed. Real Chromium and fixture FastAPI sign-in/sign-out, image decode, both themes at 320×700, 360×800, 768×900, 667×360 and 1440×900, forced-colors and missing-asset fallback passed. Dark/light desktop and mobile screenshots were inspected. No unexpected page errors. Local Windows visual acceptance remains outstanding.

## M7 dashboard organization addendum

- Executive Overview: compact page header retains Refresh and groups copy-link, save, print and export in Report actions. Filters start collapsed with the applied scope and comparison controls visible. Expanding reveals the existing date and dimension controls; applying, resetting, comparison, URL restoration and drill-down retain their original meaning.
- Three financial KPI cards and a compact operational metrics strip replace six equally large cards. Exact figures and sparklines are retained; unavailable comparisons are still explained without redundant dashes.
- Monthly performance and Profitability watch sit side by side where space permits. Regional and category breakdowns use horizontal charts and share a consistent card layout. Chart/table, metrics, sorting, cross-filtering and scoped CSV remain available.
- Business Explorer: data-scope and ranking controls are grouped in a collapsible filter section. Ranking, Scatter and Table are separate views of the same applied result, rather than stacked full-size charts and tables. The Table view retains every returned group and the original record limit. Saved reports use a responsive card grid.
- The report menu supports keyboard Escape and outside-pointer dismissal. Filters, cards, charts and result views adapt to narrow containers. No dependency, backend, data, identity, SQL security, API contract or login artwork changes.

Pre-delivery verification: all 56 existing frontend tests passed, production build and lint passed. Chromium with the real FastAPI service and isolated fixture databases verified collapsed/expanded controls, report actions, chart/table controls, sort, cross-filter, print/PDF, six Explorer modes, net-loss filter, ranking/scatter/table, exact CSV, report persistence and ownership, quality checks, Viewer access, both themes and all seven admin routes at 320/360/768/1440 px without whole-page horizontal overflow. Zero uncaught JavaScript page errors. Desktop and mobile screenshots use fixture data, not the user's live dataset. Local Windows visual acceptance remains required.
