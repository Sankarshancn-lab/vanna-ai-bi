# V2 M6 — Workspace experience and responsive UI

Baseline: M5 commit `2f7db38f7ece0c149dc985c55e50905cf0fe8f19`.

## Scope

- Group navigation into analytics and workspace areas; keep existing role and password-change guards.
- Keep the selected dataset across workspace navigation, including invalid explicit links without silent fallback. Dataset changes stay on the current analytics or catalog page and reset incompatible filters.
- Refresh the catalog after an import, show imported dataset metadata, and retain the distinction between preview and activation.
- Offer persistent sidebar preference, mobile navigation, clearer readiness state, route loading/error feedback and retry.
- Improve shared spacing, keyboard focus, dark/light appearance, wide-table containment, predictive cards, and report search. Reports span all datasets and open their saved dataset.
- Retain M1–M5 APIs, model calculations, authentication, storage and dependencies. No universal schema support is introduced here. Original Superstore's existing year-comparison feature remains limited to its supported years.

## Candidate checks

- Baseline archive integrity and commit identity checked.
- Frontend pure logic regression: 85/85 tests passed, including four new workspace navigation tests.
- Production frontend compilation and lint require installed frontend dependencies. Responsive browser rendering and authenticated acceptance remain pending; the candidate environment has no usable Chromium binary or installed frontend modules.
- Run the Windows offline release check after applying. Do not claim acceptance or commit until all gates and manual checks pass.

## Manual acceptance on Windows

- Log in with admin and read-only roles. Confirm permitted links, denied restricted routes, and required-password-change flow.
- Open Overview, Explorer, Predictive, Analyst, Saved reports and Dataset library. Check navigation, refresh, loading/errors, retry and sign-out.
- Select an imported dataset from each relevant route; confirm current page stays open, data belongs to the new dataset, URL and navigation preserve the scope. Open a deliberately malformed dataset link and confirm it does not query Original.
- Import and preview a valid retail file, then open its dashboard; verify catalog refresh. Check that profile and user administration do not show the dataset selector.
- Verify predictive results for Original and insufficient-history response for the short sample; verify report search, open, rename, remove and exports.
- Check light/dark mode, collapsed sidebar after reload, and keyboard navigation. At approximately 320, 390, 768, 1024 and 1440 px, check mobile menu, chart labels, controls and wide tables; table scrolling must stay inside the table container.
- Check the readiness indicator with Ollama available; verify deployment gates separately. Record actual results below.

## Windows acceptance results

Pending.
