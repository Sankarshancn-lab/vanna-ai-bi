# M13 — continuous login background and glass panels

A visual-only portal update for the M9 Superstore release. M11A dataset imports
are deferred and are not included. The existing local WebP is reused.

- The full enterprise portal draws one cover-size Indigo Data Loom background.
- Both grid columns are transparent. The preview and sign-in card have separately
  translucent fills and subtle blur; the text and controls retain full opacity.
- Dark mode uses a navy glass card; light mode uses translucent pale glass.
  Mobile keeps the same artwork, with no left showcase at small widths.
- Only the portal stylesheet and deployment source-refresh helper are changed,
  plus refresh tests and this acceptance note. No business database, accounts,
  authentication rules, API contracts, model, datasets or dependencies are changed.

## Acceptance

1. Run the guarded installer dry run and install. Keep its printed source backup.
2. Frontend: `node --test tests/*.test.mjs`, `npm run build`, `npm run lint`.
3. For existing Docker deployment, stop native servers and run
   `python -m api.deploy_local stop`, `python -m api.deploy_local refresh`,
   `python -m api.deploy_local start`, and `python -m api.deploy_local check`.
   **Do not prepare a second time.** Refresh copies only source into a new context,
   retains the old context, and preserves all runtime state.
4. Open the existing app on port 8080 and sign out. The artwork should be visible
   across both panels and through both cards. Check email/username toggle,
   password entry, invitation account creation, MFA if enabled, dark/light
   switch and small-screen layout. Confirm real sign-in and overview still work.
5. Test a viewport around 390 px wide: no horizontal scrolling; sign-in remains
   readable. Windows forced-colors mode removes decorative art.

The isolated browser uses fixture sign-in method responses to check the layout and
form navigation; actual authenticated acceptance is on the user's deployment.
