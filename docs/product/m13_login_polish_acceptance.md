# M13 login polish — final presentation layer

Applies after M13 transparent glass portal. No M11 dataset import, database,
API, SQL, authentication policy, dependency or Docker runtime state changes.

## Visual and interaction details

- A single brand header and theme toggle, aligned footer, responsive content
  grid and compact sign-in header preserve more vertical space on laptops.
- Full-screen existing Indigo Data Loom image, contrasting navy glass panel
  (dark theme) or pale glass panel (light theme), with controls at full opacity.
  The decorative image remains visible through both glass panels; a moderate
  blur and stronger field backgrounds improve legibility.
- The illustrative preview now calculates its annual KPIs from a fixed sample
  series. It is explicitly labelled illustrative and never reads the actual
  private dataset. The Sales/Analyst switch changes consistent metrics and
  monthly values; arrow keys, Home/End and mouse select months.
- Initial sign-in does not programmatically focus the identifier, reducing
  browser password-manager popups on load. Native autofill is unchanged;
  focus moves to the relevant field when the user selects a mode, enters
  the password/MFA step or returns from registration.
- Workspace selection, invitation registration, MFA, recovery, and unsupported
  external provider controls retain their existing behavior and API contract.

## Acceptance

1. Run guarded installer dry run, then install. Keep the printed backup.
2. Run frontend `node --test tests/*.test.mjs`, `npm run build`, `npm run lint`.
3. Existing Docker deployment: `python -m api.deploy_local stop`,
   `python -m api.deploy_local refresh`, `python -m api.deploy_local start`,
   then `python -m api.deploy_local check`. Do not run prepare again.
4. At port 8080, inspect the sign-in screen (including after sign-out) on desktop
   and mobile. Switch theme. Toggle Sales/Analyst and select a month.
   Confirm chart figures are clearly marked illustrative. Enter an assigned
   username and password, complete MFA if configured, and verify the workspace.
   Check existing invitation and unsupported-provider screens.
5. Force-colors mode removes the decorative background. Short phone screens and
   longer MFA/registration screens may scroll vertically; no horizontal
   scrolling. Verify dashboard figures and session behavior unchanged.

Browser visual and interaction acceptance used mock authentication responses
at 1880x912, 1520x724, 1366x768, 390x844 and 320x568 in both themes.
This does not replace real account verification in the user's local deployment.
