# Phase 5A — database-free application foundation

**Status:** independently implemented GUI development preview on Phase 3.
Phase 4 operational forecasting is paused, not completed by this work.

See [GUI setup, architecture, scenarios and tests](../../gui/README.md).

The Phase 5 branch deliberately adds an isolated GUI project without
changing the root uv lock/environment, research data, notebooks, runner,
model selection or operational forecasting code. It can be reviewed
and merged independently of Phase 4. Live adapter integration will
depend on Phase 4's verified contracts and real-data acceptance.

Acceptance:
- deterministic synthetic schedule, forecasts and team form;
- labeled unavailable live mode, with no automatic demo fallback;
- local authenticated dashboard, prediction filters, matchup comparison,
  system status, responsive navigation;
- regression tests without private data, model artifacts or database;
- explicit deferred real-data, persistent accounts, deployment and
  model-management work.

No production model activation or real-world forecasting claim is made.
