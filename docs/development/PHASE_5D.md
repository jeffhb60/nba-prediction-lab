# Phase 5D — Research workspace presentation

Phase 5D redesigns the isolated GUI over 5C. It does not change the
modeling environment, authentication, database contracts or forecast logic.
The real-data adapter remains a separate Phase 5E task. The Phase 4 branch
and its acceptance process remain independent.

## Visual system

- Midnight navy / blue, with a coordinated cool-white light theme; dark
  is the default. All pages share semantic color tokens and compact type.
- Theme preference is saved in browser localStorage for this origin only;
  no credentials, data or user identity are stored there. Login and
  authenticated pages share the setting. Restricted storage falls back
  to dark mode and still permits switching for the current session.
- Flat panels, small corner radii, restrained status treatments and a
  smaller navigation/header replace decorative cards and slogans.
- Overview and Predictions use a scroll-contained sortable forecast
  table. Away @ home is explicit; home margin and total are signed/units
  labeled; tipoff displays ET, all-date results include dates, missing
  forecasts remain unavailable, and final scores are separate from estimates.
  Sort direction can be toggled via the corresponding column header.
  Missing numeric estimates sort last in either direction.
- Matchup details, history, performance, registry rehearsal and
  system administration retain their existing APIs and controls.
  Plotly charts use palette-aware labels, gridlines and series colors.
- Keyboard-visible focus, accessible sort indicators, text status labels,
  reduced-motion support and contained horizontal tables support smaller
  screens without hiding important columns.

## Run and verify

From the repository root, on the Phase 5 GUI branch:

```powershell
uv run --project gui --locked python -m unittest discover -s gui/tests -v
Push-Location .\gui\frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
Pop-Location
.\gui\start.ps1
```

Use existing persistent GUI accounts; no new account or database setup
is required. If browser binaries are not present, install Chromium
using `npx.cmd playwright install chromium` from gui/frontend.

The theme preference is local to the browser, not the shared account
store. No new network services, dependencies, source calls or model
activation are introduced. Browser tests continue to use disposable
synthetic fixtures. Validate live-data integration separately in 5E.
