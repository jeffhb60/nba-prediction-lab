# TEST — complete test catalog

Every test below is mapped to its source method, fixture setup, dependencies and behavior. The assertions are compact excerpts of the actual test, rather than claims of real historical evaluation.
Run commands from the checkout root; full offline suite contains 200 tests in 35 files, with one separate live test.

```powershell
uv run --no-sync python runner.py tests run --profile quick
uv run --no-sync python runner.py tests run --profile standard
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py tests run --group features
uv run --no-sync python runner.py tests run --group operational
uv run --no-sync python runner.py tests run --test test_artifacts.py::ArtifactTests::test_unsafe_paths
uv run --no-sync python runner.py tests run --all --backend unittest
```

Use --dry-run to inspect selected paths. Quick uses the explicit quick allowlist; standard omits the booster and nested tuning modules; full includes every offline module. A group or individual test overrides profile filtering. See [test profile source](../../src/nba_prediction_lab/execution/testing.py).
Pytest uses Python-level capture (--capture=sys) for legacy tuning progress on Windows, disables external plugin autoload, and excludes the live group unless explicitly requested. A skip for missing libraries is not a full pass. Use [installation](installation.md) for dependency tiers.
Only run live with `uv run --no-sync python runner.py tests run --group live --live`. It requires local configured Hub and certificates. Expensive historical rebuilds are not test cases.

## Shared fixtures and dependency guards

- [ExperimentFixture](../../tests/fixtures.py): temporary 38-game development export, two synthetic games per season, zero features plus an intentional missing value, alternating labels, hashed manifest and independent audit. fit() trains a dummy classifier with imputation and a three-season window. Cleanup is registered on the TestCase.
- The class-level skip guards and any method-level guards are listed below as source expressions. A class without a guard uses its standard-library or imported local helpers; imports within individual methods may require the libraries identified by the assertions/fixtures.
- For each test, the class setup applies unless it has no setUp; local fixture excerpts identify test-specific input construction, mutations, mocks or context managers. Source links identify exact code and complete assertions. All offline data/model fixtures are synthetic.

## Artifacts

Synthetic archive, cleanup, restore, integrity and path-safety cases.

### [test_artifacts.py](../../tests/artifacts/test_artifacts.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_artifacts.py`.

Module dependencies: `import json`, `import os`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from nba_prediction_lab.artifacts import management as m`, `from nba_prediction_lab.artifacts.catalog import safe, inventory`, `from nba_prediction_lab.execution.registry import REGISTRY`, `from nba_prediction_lab.execution.engine import receipt_path, rendered_path`.

**ArtifactTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: `t = TemporaryDirectory()`, `self.root = Path(t.name)`, `self.receipt = receipt_path(REGISTRY[21]).as_posix()`, `self.rendered = rendered_path(REGISTRY[21]).as_posix()`, `self.other = rendered_path(REGISTRY[7]).as_posix()`, `self.protected = ('data/holdout-v1/2025-26/labels.parquet', 'data/development-v1/predictors.parquet', 'artifacts/production/verified/model.jobli…`, `alias_dir = TemporaryDirectory()`; [complete setup](../../tests/artifacts/test_artifacts.py#L15).

- [`ArtifactTests::test_catalog_and_preview`](../../tests/artifacts/test_artifacts.py#L42) — Catalog and preview.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertIn(self.receipt, paths)`, `self.assertNotIn('artifacts/runs/unregistered', paths)`, `self.assertNotIn('.secrets', paths)`, `self.assertIsNone(m.clean(self.root, group='tuning'))`, `self.assertTrue((self.root / self.receipt).exists())`; 1 further assertion(s) in source.
- [`ArtifactTests::test_clean_archive_restore_and_protected`](../../tests/artifacts/test_artifacts.py#L53) — Clean archive restore and protected.
  - Inputs/setup: `name = m.clean(self.root, group='tuning', confirm='CLEAN')`, `(_, rows) = m.verify_archive(self.root, name)`.
  - Expected behavior: `self.assertFalse((self.root / self.receipt).exists())`, `self.assertFalse((self.root / self.rendered).exists())`, `self.assertTrue((self.root / self.other).exists())`, `self.assertEqual({r['path'] for r in rows}, {self.receipt, self.rendered})`, `self.assertEqual((self.root / self.rendered).read_text(), self.rendered)`; 1 further assertion(s) in source.
- [`ArtifactTests::test_temporary_level_and_all`](../../tests/artifacts/test_artifacts.py#L67) — Temporary level and all.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertFalse((self.root / self.receipt).exists())`, `self.assertTrue((self.root / self.rendered).exists())`, `self.assertFalse((self.root / self.other).exists())`, `self.assertTrue(all(((self.root / p).exists() for p in self.protected)))`.
- [`ArtifactTests::test_archive_copy_and_tamper`](../../tests/artifacts/test_artifacts.py#L75) — Archive copy and tamper.
  - Inputs/setup: `name = m.archive(self.root, group='tuning', apply=True)`, `(folder, rows) = m.verify_archive(self.root, name)`.
  - Expected behavior: `self.assertTrue((self.root / 'results/local/tuning/linear.json').exists())`, `self.assertTrue(any((r['payload'] == 'payload/results/development/tuning/linear.json' for r in rows)))`, `self.assertTrue(all((not r['path'].startswith('data/holdout') for r in rows)))`, `self.assertRaises(ValueError) when m.verify_archive(self.root, name)`.
- [`ArtifactTests::test_restore_conflict_and_lock`](../../tests/artifacts/test_artifacts.py#L85) — Restore conflict and lock.
  - Inputs/setup: `name = m.clean(self.root, group='tuning', confirm='CLEAN')`, `m.writer(self.root)`.
  - Expected behavior: `self.assertEqual((self.root / self.rendered).read_text(), 'new version')`, `self.assertRaises(ValueError) when m.restore(self.root, name=name, confirm='RESTORE')`, `self.assertRaises(FileExistsError) when m.clean(self.root, confirm='CLEAN')`.
- [`ArtifactTests::test_unsafe_paths`](../../tests/artifacts/test_artifacts.py#L95) — Unsafe paths.
  - Inputs/setup: `self.subTest(bad=bad)`.
  - Expected behavior: `self.assertRaises(ValueError) when safe(self.root, bad)`, `self.assertRaises(ValueError) when safe(self.root, 'workspace/linked-secret.json')`.

## Data

Configuration, read-only Hub contract, snapshot/export/partition and temporal dataset checks.

### [test_config.py](../../tests/data/test_config.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_config.py`.

Module dependencies: `import tempfile`, `import unittest`, `from pathlib import Path`, `from unittest.mock import patch`, `import check_hub`, `from hub_config import CheckError, load_settings`.

**SettingsTests** — base: `unittest.TestCase`; class guard/patch: `patch.dict('os.environ', {}, clear=True)`.
Class fixture: `directory = tempfile.TemporaryDirectory()`, `self.root = Path(directory.name)`; [complete setup](../../tests/data/test_config.py#L12).

- [`SettingsTests::test_no_file`](../../tests/data/test_config.py#L18) — No file.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual(load_settings(root=self.root).key, '')`.
- [`SettingsTests::test_file`](../../tests/data/test_config.py#L21) — File.
  - Inputs/setup: `settings = load_settings(root=self.root)`.
  - Expected behavior: `self.assertEqual(settings.key, 'fake=key')`, `self.assertEqual(settings.ca, str(self.root / 'local ca.pem'))`, `self.assertNotIn('fake', repr(settings))`.
- [`SettingsTests::test_priority`](../../tests/data/test_config.py#L31) — Priority.
  - Inputs/setup: `patch.dict('os.environ', NBA_HUB_API_KEY='env', NBA_HUB_CA_FILE='wrong')`, `settings = load_settings('cli.pem', root=self.root)`.
  - Expected behavior: `self.assertEqual(settings.key, 'env')`, `self.assertEqual(settings.ca, str(self.root / 'cli.pem'))`.
- [`SettingsTests::test_fail_closed`](../../tests/data/test_config.py#L39) — Fail closed.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertNotIn('fake', str(error.exception))`, `self.assertRaises(CheckError) when load_settings(root=self.root)`.
- [`SettingsTests::test_no_prompt`](../../tests/data/test_config.py#L47) — No prompt.
  - Inputs/setup: `patch('sys.argv', ['check_hub.py'])`, `patch('check_hub.load_settings', return_value=load_settings(root=self.root))`, `patch('check_hub.ssl.create_default_context')`.
  - Expected behavior: `tls.assert_called_once_with(cafile=None)`, `prompt.assert_not_called()`, `check.assert_called_once()`.

### [test_dataset.py](../../tests/data/test_dataset.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_dataset.py`.

Module dependencies: `import importlib.util`, `import unittest`, `from research_dataset import folds, audit_timing`.

**DatasetTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(importlib.util.find_spec('pandas'), 'Optional research environment')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`DatasetTests::test_folds`](../../tests/data/test_dataset.py#L7) — Folds.
  - Inputs/setup: `seasons = ['2020-21', '2021-22', '2022-23', '2023-24', '2024-25']`, `y = pd.DataFrame({'season': seasons, 'game_date': pd.to_datetime([s[:4] + '-12-01' for s in seasons])})`, `y.loc[4, 'season'] = '2025-26'`.
  - Expected behavior: `self.assertEqual([len(t) for _, t, v in folds(y)], [1, 2, 3, 4])`, `self.assertRaises(ValueError) when list(folds(y))`.
- [`DatasetTests::test_timing`](../../tests/data/test_dataset.py#L15) — Timing.
  - Inputs/setup: `g = pd.DataFrame({'game_id': ['a', 'b', 'c'], 'game_date': ['2024-10-01', '2024-10-01', '2024-10-02']})`, `f = pd.DataFrame({'canonical_game_id': ['a', 'b', 'c'], 'canonical_team_id': ['A'] * 3, 'game_date': g.game_date, 'history_games': [0, 0, 2], 'l…`, `f.loc[2, 'last5_margin'] = 1`.
  - Expected behavior: `self.assertRaises(ValueError) when audit_timing(g, f)`.

### [test_hub.py](../../tests/data/test_hub.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_hub.py`.

Module dependencies: `import unittest`, `from unittest.mock import patch`, `from check_hub import CheckError, check, fetch`.

**HubTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: `self.paths = []`, `self.registry = {'registry_version': 1, 'datasets': [{'name': 'games'}, {'name': 'team-features'}]}`, `self.game = dict(game_id='0022400001', game_type='regular_season', home_team_id='a', away_team_id='b', home_score=101, away_score=98)`, `self.feature = dict(game_id='0022400001', game_type='regular_season', season='2024-25', team_id=1, canonical_game_id='g', last5_games=4, last10_…`; [complete setup](../../tests/data/test_hub.py#L8).

- [`HubTests::test_scope`](../../tests/data/test_hub.py#L25) — Scope.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual(self.paths, ['/v1/datasets'] + [f'/v1/datasets/{name}/rows?season=2024-25&game_type=regular_season&limit=2&offset=0' for name in ('games', 'team-features')])`.
- [`HubTests::test_registry`](../../tests/data/test_hub.py#L32) — Registry.
  - Inputs/setup: `self.registry['datasets'] = []`.
  - Expected behavior: `self.assertRaises(CheckError, check, self.get)`.
- [`HubTests::test_missing_column`](../../tests/data/test_hub.py#L36) — Missing column.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(CheckError, check, self.get)`.
- [`HubTests::test_numeric_id`](../../tests/data/test_hub.py#L40) — Numeric id.
  - Inputs/setup: `self.game['game_id'] = 22400001`.
  - Expected behavior: `self.assertRaises(CheckError, check, self.get)`.
- [`HubTests::test_wrong_season`](../../tests/data/test_hub.py#L44) — Wrong season.
  - Inputs/setup: `self.feature['season'] = '2025-26'`.
  - Expected behavior: `self.assertRaises(CheckError, check, self.get)`.
- [`HubTests::test_redirect_rejected`](../../tests/data/test_hub.py#L49) — Redirect rejected.
  - Inputs/setup: `connection.return_value.getresponse.return_value.status = 302`.
  - Expected behavior: `self.assertRaises(CheckError, fetch, '/v1/datasets', 'fake', None)`, `connection.return_value.request.assert_called_once_with('GET', '/v1/datasets', headers={'X-API-Key': 'fake'})`.
  - Additional guard: `patch('check_hub.HTTPSConnection')`.

### [test_refresh.py](../../tests/data/test_refresh.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_refresh.py`.

Module dependencies: `import importlib.util`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from unittest.mock import Mock`, `from research_data import Hub, CheckError, endpoint`.

**ScopeTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ScopeTests::test_independent_scope`](../../tests/data/test_refresh.py#L19) — Independent scope.
  - Inputs/setup: `hub = Mock(schemas={'games': [], 'regular-team-games': []})`.
  - Expected behavior: `self.assertRaises(CheckError, endpoint, 'games', '2025-26')`, `self.assertRaises(CheckError, Hub.refresh_export, hub, 'games', '2026-27')`, `self.assertRaises(CheckError, Hub.refresh_export, hub, 'regular-team-games', '2025-26')`, `self.assertNotIn('game_type', hub._download.call_args.args[0])`.

**RefreshTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(READY, 'Install requirements-modeling.txt')`.
Class fixture: `tmp = TemporaryDirectory()`, `self.root = Path(tmp.name)`, `self.rows = pd.DataFrame(dict(season=[sr.LIVE] * 2, GAME_ID=['00260001'] * 2, TEAM_ID=['123', '456'], GAME_DATE=['2026-11-01'] * 2, PTS=['100', …`; [complete setup](../../tests/data/test_refresh.py#L30).

- [`RefreshTests::test_snapshots`](../../tests/data/test_refresh.py#L38) — Snapshots.
  - Inputs/setup: `hub = Mock(schemas={'regular-team-games': [(k, 'text') for k in self.rows]})`, `hub.refresh_export.return_value = self.rows.to_parquet()`, `(a, b) = (sr.capture(hub, self.root), sr.capture(hub, self.root))`.
  - Expected behavior: `self.assertNotEqual(a['snapshot'], b['snapshot'])`, `self.assertEqual(a['completed'], 1)`, `self.assertEqual(a['schedule'], 'unavailable')`, `self.assertEqual(a['prospective_predictions'], 0)`, `self.assertEqual(result.game_id, '00260001')`; 3 further assertion(s) in source.
- [`RefreshTests::test_invalid_live_rows`](../../tests/data/test_refresh.py#L52) — Invalid live rows.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError, sr.completed_games, bad)`.
- [`RefreshTests::test_holdout_and_refit`](../../tests/data/test_refresh.py#L57) — Holdout and refit.
  - Inputs/setup: `fixture = fixtures.ExperimentFixture()`, `key = lab.register('fixture', *fixture.fit(), root=root)`, `(x, y, fp) = lab.development(root)`.
  - Expected behavior: `self.assertRaises(ValueError, final.evaluate_selected, key, root=root)`, `self.assertRaises(FileNotFoundError, final.refit_selected, key, root=root)`, `self.assertEqual(result['games'], 2)`, `self.assertRaises(FileExistsError, final.evaluate_selected, key, confirm=True, root=root)`, `self.assertEqual(lab.read(path / 'manifest.json')['training_seasons'], ['2023-24', '2024-25', '2025-26'])`; 2 further assertion(s) in source.
- [`RefreshTests::test_freeze_complete_season`](../../tests/data/test_refresh.py#L89) — Freeze complete season.
  - Inputs/setup: `(games, boxes, players) = ([], [], [])`, `(g, b, p) = map(pd.DataFrame, [games, boxes, players])`, `(f, _) = replay(g, b, p, sr.LOCKED, holdout=True)`.
  - Expected behavior: `self.assertRaises(CheckError, sr.build_season, g, f, sr.LOCKED)`, `self.assertEqual(hub.refresh_export.call_count, 4)`, `self.assertEqual(report['games'], 1230)`, `self.assertEqual(report['features'], 130)`, `self.assertEqual(sr.freeze(hub, self.root), report)`.
- [`RefreshTests::test_mexico_designation`](../../tests/data/test_refresh.py#L131) — Mexico designation.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertTrue(pd.isna(sr.completed_games(self.rows).iloc[0].neutral_site))`, `self.assertEqual(game.home_team, '1610612754')`, `self.assertEqual(game.away_team, '1610612743')`, `self.assertEqual(game.home_score, 95)`, `self.assertEqual(game.away_score, 100)`; 1 further assertion(s) in source.
- [`RefreshTests::test_neutral_identity_guards`](../../tests/data/test_refresh.py#L141) — Neutral identity guards.
  - Inputs/setup: `correct = self.mexico().assign(MATCHUP=['DEN @ IND', 'IND vs. DEN'])`.
  - Expected behavior: `self.assertTrue(sr.completed_games(correct).iloc[0].neutral_site)`, `self.assertRaises(ValueError, sr.completed_games, bad)`.
- [`RefreshTests::test_unreviewed_ambiguity`](../../tests/data/test_refresh.py#L149) — Unreviewed ambiguity.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Ambiguous home designation') when sr.completed_games(self.mexico().assign(GAME_ID='0022600190'))`.

### [test_research.py](../../tests/data/test_research.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_research.py`.

Module dependencies: `import importlib.util`, `import io`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from research_data import CheckError, SEASONS, audit, endpoint, snapshot`.

**ScopeTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ScopeTests::test_boundaries`](../../tests/data/test_research.py#L13) — Boundaries.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual((SEASONS[0], S, len(SEASONS)), ('2006-07', '2024-25', 19))`, `self.assertRaises(CheckError, endpoint, 'player-features', S)`, `self.assertRaises(CheckError, endpoint, 'games', season)`.

**ResearchTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(importlib.util.find_spec('pandas') and importlib.util.find_spec('pyarrow'), 'Optional research environment')`.
Class fixture: `self.games = pd.DataFrame([dict(game_id='001', season_id='nba:season:' + S, game_type='regular_season', home_team_id='A', away_team_id='B', home…`, `self.features = pd.DataFrame([dict(canonical_game_id='001', canonical_team_id=t, season=S, definition_version='historical-features-v1', game_typ…`, `self.frames = {'games': self.games, 'team-features': self.features}`; [complete setup](../../tests/data/test_research.py#L23).

- [`ResearchTests::test_pairing`](../../tests/data/test_research.py#L39) — Pairing.
  - Inputs/setup: `self.features.loc[1, 'canonical_team_id'] = 'A'`, `report = audit(self.games, self.features, S)`.
  - Expected behavior: `self.assertEqual((report['missing_pairs'], report['duplicate_pairs']), (1, 1))`.
- [`ResearchTests::test_wrong_partition`](../../tests/data/test_research.py#L44) — Wrong partition.
  - Inputs/setup: `self.features['season'] = '2025-26'`.
  - Expected behavior: `self.assertRaises(CheckError, audit, self.games, self.features, S)`.
- [`ResearchTests::test_cache`](../../tests/data/test_research.py#L48) — Cache.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `first = snapshot(self, S, root)`.
  - Expected behavior: `self.assertEqual(first['missing_pairs'], 0)`, `self.assertEqual(first, snapshot(None, S, root))`, `self.assertRaises(CheckError, snapshot, None, S, root)`.

## Evaluation

Synthetic independent holdout and margin-decomposition protocol checks; no real holdout.

### [test_holdout_replay.py](../../tests/evaluation/test_holdout_replay.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_holdout_replay.py`.

Module dependencies: `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from unittest.mock import patch`, `from tests import fixtures`.

**ReplayTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `self.games = pd.DataFrame(dict(season=[h.SEASON] * 3, game_date=pd.to_datetime(['2025-10-21', '2025-10-21', '2025-10-24']), home_team_id=['a', '…`, `self.x = pd.DataFrame(dict(home_history_games=[0, 0, 1], away_history_games=[0, 0, 1]))`, `self.y = pd.DataFrame(dict(total=[220, 210, 221], margin=[10, -6, 9]))`, `self.state = h.cold.History()`; [complete setup](../../tests/evaluation/test_holdout_replay.py#L16).

- [`ReplayTests::test_explicit_confirmation_before_read`](../../tests/evaluation/test_holdout_replay.py#L24) — Explicit confirmation before read.
  - Inputs/setup: `patch.object(h, 'snapshot')`.
  - Expected behavior: `spy.assert_not_called()`, `self.assertRaises(PermissionError) when h.replay(Path('.'), {})`.
- [`ReplayTests::test_pin`](../../tests/evaluation/test_holdout_replay.py#L30) — Pin.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError) when h.selected({'replacement': True})`.
- [`ReplayTests::test_entire_day_precedes_updates`](../../tests/evaluation/test_holdout_replay.py#L34) — Entire day precedes updates.
  - Inputs/setup: `original = h.chronology(self.state, self.games, self.x, self.y, quote)`, `after = h.chronology(self.state, self.games, self.x, self.y, quote)`.
  - Expected behavior: `pd.testing.assert_frame_equal(original.iloc[:2], after.iloc[:2])`, `self.assertNotEqual(original.elo_gap.iloc[2], after.elo_gap.iloc[2])`, `self.assertFalse(self.state.current)`, `self.assertNotIn('margin', X)`.
- [`ReplayTests::test_bad_history`](../../tests/evaluation/test_holdout_replay.py#L45) — Bad history.
  - Inputs/setup: `self.x.at[0, 'away_history_games'] = 1`.
  - Expected behavior: `self.assertRaises(ValueError) when h.chronology(self.state, self.games, self.x, self.y, lambda x, z: z)`.
- [`ReplayTests::test_reject_live`](../../tests/evaluation/test_holdout_replay.py#L50) — Reject live.
  - Inputs/setup: `self.games['season'] = '2026-27'`.
  - Expected behavior: `self.assertRaises(ValueError) when h.chronology(self.state, self.games, self.x, self.y, lambda x, z: z)`.
- [`ReplayTests::test_reuse_and_tamper`](../../tests/evaluation/test_holdout_replay.py#L55) — Reuse and tamper.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `policy = {'version': 'test'}`.
  - Expected behavior: `pd.testing.assert_frame_equal(frame, self.x)`, `spy.assert_not_called()`, `self.assertRaises(ValueError) when h.saved(root, policy)`.
- [`ReplayTests::test_thresholds`](../../tests/evaluation/test_holdout_replay.py#L73) — Thresholds.
  - Inputs/setup: `values = dict(mae=11.25, coverage80=0.76, coverage95=0.98)`.
  - Expected behavior: `self.assertTrue(all(report.gates('margin', values).values()))`, `self.assertFalse(report.gates('margin', dict(values, mae=11.251))['mae'])`, `self.assertFalse(report.gates('home_win', {})['ece'])`.
- [`ReplayTests::test_constant_feature`](../../tests/evaluation/test_holdout_replay.py#L79) — Constant feature.
  - Inputs/setup: `drift = report.shift(pd.Series([2.0, 2.0]), pd.Series([3.0, None]))`.
  - Expected behavior: `self.assertIsNone(drift['standardized_shift'])`, `self.assertEqual(drift['missing_shift'], 0.5)`.

### [test_margin_review.py](../../tests/evaluation/test_margin_review.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_margin_review.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**MarginReviewTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `self.f = pd.DataFrame(dict(game_date=pd.date_range('2025-10-21', periods=4), home_team_id=['A', 'B', 'A', 'B'], away_team_id=['B', 'A', 'B', 'A'…`, `self.d = pd.DataFrame(dict(actual=[5, -12, 21, -10], prediction=[3, -13, 4, -7], history=[2, 9, 12, 40]))`; [complete setup](../../tests/evaluation/test_margin_review.py#L12).

- [`MarginReviewTests::test_reconciliation`](../../tests/evaluation/test_margin_review.py#L20) — Reconciliation.
  - Inputs/setup: `result = m.analyze(self.f, self.d)`.
  - Expected behavior: `self.assertEqual(result['largest'][0]['actual'], 30)`, `self.assertAlmostEqual(result['teams'][0]['bias'], -result['teams'][1]['bias'])`, `self.assertAlmostEqual(sum((r['contribution'] for r in groups)), result['change'])`, `self.assertAlmostEqual(sum((r['excess_points'] for r in groups)), result['excess_points'])`.
- [`MarginReviewTests::test_signed_favorites`](../../tests/evaluation/test_margin_review.py#L29) — Signed favorites.
  - Inputs/setup: `f = m.diagnostics(pd.DataFrame(dict(prediction=[8, -8], actual=[13, -13], history=[0, 1])))`.
  - Expected behavior: `self.assertEqual(f.favorite_error.mean(), -5)`, `self.assertEqual(f.error.mean(), 0)`.
- [`MarginReviewTests::test_disagreement`](../../tests/evaluation/test_margin_review.py#L34) — Disagreement.
  - Inputs/setup: `rows = m.winner_review(self.f)`.
  - Expected behavior: `self.assertEqual(rows[2]['games'], 2)`, `self.assertEqual(rows[2]['challenger_correct'], 1)`, `self.assertEqual(sum((r['games'] for r in rows[3:])), 4)`.
- [`MarginReviewTests::test_overtime`](../../tests/evaluation/test_margin_review.py#L40) — Overtime.
  - Inputs/setup: `players = pd.DataFrame([(0, 'A', i, '53:00') for i in range(5)] + [(0, 'B', i, 53.0) for i in range(5)], columns=['canonical_game_id', 'canonica…`, `players.at[0, 'MIN'] = None`.
  - Expected behavior: `self.assertEqual(m.overtime(players, self.f)[0], 'likely_OT')`, `self.assertEqual(m.overtime(players, self.f)[0], 'unknown')`.
- [`MarginReviewTests::test_missing_band`](../../tests/evaluation/test_margin_review.py#L48) — Missing band.
  - Inputs/setup: `d = m.diagnostics(self.d)`, `t = m.diagnostics(self.d.assign(prediction=35))`, `groups = m.decompose(d, t, 'predicted_band')`.
  - Expected behavior: `self.assertIsNone(next((r['within'] for r in groups if r['group'] == '30+')))`.
- [`MarginReviewTests::test_bad_probability`](../../tests/evaluation/test_margin_review.py#L54) — Bad probability.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError) when m.winner_review(self.f.assign(champion_home_win=1.1))`.

## Execution

Registry, isolated execution, cache, model lineage, serialization and profile safety.

### [test_execution_architecture.py](../../tests/execution/test_execution_architecture.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_execution_architecture.py`.

Module dependencies: `import importlib.util`, `import json`, `from pathlib import Path`, `import subprocess`, `import sys`, `from tempfile import TemporaryDirectory`, `import unittest`, `from unittest.mock import patch`, `from nba_prediction_lab.execution import engine`, `from nba_prediction_lab.execution.registry import REGISTRY, select, validate_registry`, `from nba_prediction_lab.shared import lineage`, `from nba_prediction_lab.shared.paths import ROOT, find_root`.

**RunnerTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`RunnerTests::test_catalog_and_selectors`](../../tests/execution/test_execution_architecture.py#L18) — Catalog and selectors.
  - Inputs/setup: `self.subTest(invalid=invalid)`.
  - Expected behavior: `self.assertEqual(len(REGISTRY), 43)`, `self.assertEqual([n.number for n in select('1-5,12,35-39')], [1, 2, 3, 4, 5, 12, 35, 36, 37, 38, 39])`, `self.assertEqual([n.number for n in select('35,37,39,35')], [35, 37, 39])`, `self.assertEqual([n.number for n in select(group='holdout')], [32, 33, 34])`, `self.assertEqual(len(select(all_notebooks=True)), 43)`; 3 further assertion(s) in source.
- [`RunnerTests::test_safety_before_data_or_subprocess`](../../tests/execution/test_execution_architecture.py#L33) — Safety before data or subprocess.
  - Inputs/setup: `patch.object(engine, 'require_libraries')`, `patch.object(engine, 'paths_for')`, `patch.object(engine.subprocess, 'run')`.
  - Expected behavior: `libs.assert_not_called()`, `paths.assert_not_called()`, `process.assert_not_called()`, `self.assertRaises(PermissionError) when engine.run(select(all_notebooks=True))`, `self.assertRaises(PermissionError) when engine.authorize(select('35'), confirm_holdout='2025-26')`; 1 further assertion(s) in source.
- [`RunnerTests::test_dry_run_from_unrelated_cwd`](../../tests/execution/test_execution_architecture.py#L48) — Dry run from unrelated cwd.
  - Inputs/setup: `TemporaryDirectory()`, `result = subprocess.run([sys.executable, str(ROOT / 'runner.py'), 'notebooks', 'run', '--all', '--dry-run'], cwd=tmp, capture_output=True, text=…`.
  - Expected behavior: `self.assertIn('39 monitoring', result.stdout)`, `self.assertEqual(list(Path(tmp).iterdir()), [])`.
- [`RunnerTests::test_content_cache_and_tamper`](../../tests/execution/test_execution_architecture.py#L56) — Content cache and tamper.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`.
  - Expected behavior: `self.assertFalse(engine.valid_cache(root, entry))`, `self.assertTrue(engine.valid_cache(root, entry))`.
- [`RunnerTests::test_dependency_validation_before_child`](../../tests/execution/test_execution_architecture.py#L74) — Dependency validation before child.
  - Inputs/setup: `TemporaryDirectory()`, `patch.object(engine, 'require_libraries')`, `patch.object(engine.subprocess, 'run')`.
  - Expected behavior: `process.assert_not_called()`, `self.assertFalse((Path(tmp) / engine.STATE / 'execution.lock').exists())`, `self.assertRaises(FileNotFoundError) when engine.run(select('0'), root=Path(tmp))`.
- [`RunnerTests::test_resume_skips_completed_and_retries_failed`](../../tests/execution/test_execution_architecture.py#L82) — Resume skips completed and retries failed.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `patch.object(engine, 'require_libraries')`.
  - Expected behavior: `self.assertEqual(engine.run((entry,), root=root, resume=True)[0][1], 'cached')`, `self.assertEqual(child.call_count, 1)`, `self.assertEqual(child.call_count, 2)`.

**LineageTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`LineageTests::test_exact_migration_pairs_and_tamper`](../../tests/execution/test_execution_architecture.py#L104) — Exact migration pairs and tamper.
  - Inputs/setup: `name = 'production_refit.py'`, `TemporaryDirectory()`, `root = Path(tmp)`.
  - Expected behavior: `self.assertNotEqual(pair['before'], pair['after'])`, `self.assertFalse(lineage.code_matches(ROOT, {name: '0' * 64}))`, `self.assertTrue(lineage.code_matches(ROOT, {name: expected}))`, `self.assertFalse(lineage.code_matches(root, {name: pair['before'][0]}))`.
- [`LineageTests::test_matches_all_non_code_fields`](../../tests/execution/test_execution_architecture.py#L118) — Matches all non code fields.
  - Inputs/setup: `key = 'current_season.py'`, `old = {'source': {'snapshot': 'a'}, 'code': {key: before}}`, `new = {'source': {'snapshot': 'a'}, 'code': {key: lineage.source_digest(ROOT, key)}}`.
  - Expected behavior: `self.assertTrue(lineage.same_context(ROOT, old, new))`, `self.assertFalse(lineage.same_context(ROOT, old, dict(new, source={'snapshot': 'b'})))`.

**SerializationTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(all((importlib.util.find_spec(n) for n in ('pandas', 'numpy', 'sklearn', 'joblib'))), 'Install requirements-modeling.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`SerializationTests::test_legacy_joblib_and_module_identity`](../../tests/execution/test_execution_architecture.py#L130) — Legacy joblib and module identity.
  - Inputs/setup: `frame = pd.DataFrame({'a': [0.2, 0.7], 'b': [0.7, 0.1], 'history': [0, 10]})`, `model = canonical.Forecast('fade')`, `expected = model.predict(frame)`.
  - Expected behavior: `self.assertIs(old, canonical)`, `self.assertIs(type(restored), canonical.Forecast)`, `np.testing.assert_allclose(restored.predict(frame), expected, rtol=0, atol=0)`, `self.assertEqual(engine.file_hash(path), before)`.

### [test_test_profiles.py](../../tests/execution/test_test_profiles.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_test_profiles.py`.

Module dependencies: `import unittest`, `from nba_prediction_lab.execution.testing import selected`, `from nba_prediction_lab.shared.paths import ROOT`.

**ProfileTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ProfileTests::test_profiles_are_ordered_and_exclude_live`](../../tests/execution/test_test_profiles.py#L8) — Profiles are ordered and exclude live.
  - Inputs/setup: `quick = set(selected(ROOT, profile='quick'))`, `standard = set(selected(ROOT, profile='standard'))`, `full = set(selected(ROOT, all_tests=True))`.
  - Expected behavior: `self.assertTrue(quick < standard < full)`, `self.assertTrue(all((p.parent.name != 'live' for p in full)))`, `self.assertEqual(full, set(selected(ROOT, profile='full')))`.
- [`ProfileTests::test_group_and_file_selection`](../../tests/execution/test_test_profiles.py#L16) — Group and file selection.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertTrue(all((p.parent.name == 'features' for p in selected(ROOT, group='features'))))`, `self.assertEqual(len(selected(ROOT, test='test_artifacts.py::ArtifactTests::test_unsafe_paths')), 1)`.
- [`ProfileTests::test_live_requires_opt_in`](../../tests/execution/test_test_profiles.py#L20) — Live requires opt in.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertTrue(all((p.parent.name == 'live' for p in selected(ROOT, live=True))))`, `self.assertRaises(ValueError) when selected(ROOT, group='live')`, `self.assertRaises(ValueError) when selected(ROOT, all_tests=True, live=True)`.
- [`ProfileTests::test_conflicting_selection`](../../tests/execution/test_test_profiles.py#L27) — Conflicting selection.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError) when selected(ROOT, group='features', all_tests=True)`.

## Features

Prior-date features and independent raw replay checks.

### [test_features.py](../../tests/features/test_features.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_features.py`.

Module dependencies: `import importlib.util`, `import unittest`, `from research_features import build_season`.

**FeatureTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(importlib.util.find_spec('pandas'), 'Optional research environment')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`FeatureTests::test_prior_date_and_labels`](../../tests/features/test_features.py#L7) — Prior date and labels.
  - Inputs/setup: `s = '2024-25'`, `games = pd.DataFrame([dict(game_id=str(i), season_id='nba:season:' + s, game_type='regular_season', home_team_id='A', away_team_id='B', home_sco…`, `features = pd.DataFrame([dict(canonical_game_id=str(i), canonical_team_id=t, season=s, definition_version='historical-features-v1', game_type='r…`.
  - Expected behavior: `self.assertTrue(x.prior_league_points.iloc[:2].isna().all())`, `self.assertEqual(x.prior_league_points.iloc[2], 95.25)`, `self.assertEqual(x.diff_last10_margin.tolist(), [2, 2, 2])`, `self.assertTrue(x.neutral_site.isna().all())`, `self.assertNotIn('home_home_score', x)`; 2 further assertion(s) in source.

### [test_integrity.py](../../tests/features/test_integrity.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_integrity.py`.

Module dependencies: `import importlib.util`, `import unittest`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `from unittest.mock import Mock`, `from research_data import Hub, CheckError`, `from research_integrity import compare, dictionary, matchup, raw_inputs, replay`.

**ScopeTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ScopeTests::test_locked`](../../tests/features/test_integrity.py#L14) — Locked.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(CheckError) when Hub.integrity_export(None, 'team-box-scores', season)`.
- [`ScopeTests::test_dictionary`](../../tests/features/test_integrity.py#L19) — Dictionary.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual(len(dictionary()), 131)`.

**ReplayTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(importlib.util.find_spec('pandas'), 'Optional research dependencies')`.
Class fixture: `(games, boxes, players) = ([], [], [])`, `(self.g, self.b, self.p) = map(pd.DataFrame, (games, boxes, players))`, `game = str(i)`; [complete setup](../../tests/features/test_integrity.py#L25).

- [`ReplayTests::test_replay`](../../tests/features/test_integrity.py#L42) — Replay.
  - Inputs/setup: `(f, league) = replay(self.g, self.b, self.p, S)`, `bad = f.copy()`, `bad.loc[('5', 'A'), 'last5_points'] = 103`.
  - Expected behavior: `self.assertTrue(pd.isna(f.loc[('4', 'A'), 'last5_points']))`, `self.assertEqual(f.loc[('5', 'A'), 'last5_points'], 102)`, `self.assertEqual(f.loc[('10', 'A'), 'opponent_last10_margin'], -14.5)`, `self.assertEqual(f.loc[('15', 'A'), 'last5_adjusted_margin'], 5.5)`, `self.assertEqual(f.loc[('20', 'A'), 'last20_net_rating'], 19.5)`; 5 further assertion(s) in source.
- [`ReplayTests::test_perturbation`](../../tests/features/test_integrity.py#L58) — Perturbation.
  - Inputs/setup: `(before, league) = replay(self.g, self.b, self.p, S)`, `self.p.loc[21 * 12, 'MIN'] = '0'`, `(after, changed) = replay(self.g, self.b, self.p, S)`.
  - Expected behavior: `pd.testing.assert_frame_equal(before[mask], after[mask])`, `pd.testing.assert_series_equal(league.iloc[:22], changed.iloc[:22])`, `self.assertNotEqual(league['22'], changed['22'])`, `self.assertEqual(after.loc[('22', 'A'), 'previous_two_games_player_overlap'], 5)`.
- [`ReplayTests::test_duplicate_player`](../../tests/features/test_integrity.py#L71) — Duplicate player.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'duplicate') when replay(self.g, self.b, pd.concat([self.p, self.p.iloc[:1]]), S)`.
- [`ReplayTests::test_cache`](../../tests/features/test_integrity.py#L77) — Cache.
  - Inputs/setup: `TemporaryDirectory()`, `hub = Mock()`, `hub.integrity_export.side_effect = [self.b.to_parquet(), self.p.to_parquet()]`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'checksum') when raw_inputs(S, None, Path(d))`.
  - Additional guard: `unittest.skipUnless(importlib.util.find_spec('pyarrow'), 'Optional parquet support')`.
- [`ReplayTests::test_export_comparison`](../../tests/features/test_integrity.py#L88) — Export comparison.
  - Inputs/setup: `(f, league) = replay(self.g, self.b, self.p, S)`, `x = matchup(self.g, f, league)`, `f = f.rename_axis(['canonical_game_id', 'canonical_team_id']).reset_index()`.
  - Expected behavior: `self.assertFalse(report['predictor_mismatches'])`, `self.assertFalse(report['hub_mismatches'])`, `self.assertEqual(report['venue']['unknown'], 32)`.
  - Additional guard: `unittest.skipUnless(importlib.util.find_spec('research_dataset'), 'Requires Phase 2.3')`.
- [`ReplayTests::test_same_date_player_ambiguity`](../../tests/features/test_integrity.py#L104) — Same date player ambiguity.
  - Inputs/setup: `other = self.g.copy()`, `(other['home_team_id'], other['away_team_id']) = ('C', 'D')`, `(boxes, logs) = (self.b.copy(), self.p.copy())`.
  - Expected behavior: `self.assertEqual(ambiguous_groups(g, p), {('2', 'A'), ('z2', 'C')})`, `self.assertEqual(f.loc[('3', 'B'), 'previous_two_games_player_overlap'], 6)`, `self.assertEqual(list(share[share.isna()].index), [prefix + '0', prefix + '3'])`, `self.assertEqual(list(overlap[overlap.isna()].index), [prefix + i for i in ('0', '1', '3', '4')])`, `self.assertEqual(f.loc[(prefix + '5', team), 'last5_points'], 102)`.

## Live

Explicit local authenticated development sample only; NEVER part of offline CI.

### [test_data_hub_live.py](../../tests/live/test_data_hub_live.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_data_hub_live.py`.

Module dependencies: `import os`, `import ssl`, `import unittest`, `from nba_prediction_lab.data.check_hub import check, fetch, load_settings`.

**LiveHubTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(os.environ.get('NBA_LAB_TEST_LIVE') == '1', 'Explicit --live required')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`LiveHubTests::test_authenticated_development_sample`](../../tests/live/test_data_hub_live.py#L11) — Authenticated development sample.
  - Inputs/setup: `settings = load_settings()`, `context = ssl.create_default_context(cafile=settings.ca)`.
  - Expected behavior: `self.assertTrue(settings.key, 'Set local Hub credentials before --live')`.

## Models

Tiny synthetic model configurations, matching validation, leakage, saved-run and inference checks.

### [test_boost_suite.py](../../tests/models/test_boost_suite.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_boost_suite.py`.

Module dependencies: `import importlib.util`, `import unittest`, `from tests import fixtures`.

**ComparisonTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ComparisonTests::test_matched_only`](../../tests/models/test_boost_suite.py#L19) — Matched only.
  - Inputs/setup: `x = pd.DataFrame(dict(home_history_games=[0, 6, 10, 30], away_history_games=[1, 6, 10, 30]))`, `ref = pd.DataFrame(dict(actual=[205, 215, 220, 215], prediction=[206, 219, 233, 217], season=['A', 'A', 'B', 'B']))`, `pred = ref.assign(prediction=[205, 215, 220, 215])`.
  - Expected behavior: `self.assertEqual(first.model, 'Candidate')`, `self.assertEqual(first.gain_vs_linear, 5)`, `self.assertEqual(first.wins_vs_linear, 2)`, `self.assertEqual(first.worst_gain, 2.5)`, `self.assertEqual(tables['early'].games.sum(), 4)`; 1 further assertion(s) in source.
- [`ComparisonTests::test_invalid_inputs`](../../tests/models/test_boost_suite.py#L36) — Invalid inputs.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError, suite.pipeline, 'XGBoost', 'away_score')`, `self.assertRaises(ValueError, suite.pipeline, 'unknown', 'margin')`.
- [`ComparisonTests::test_blocked_holdout`](../../tests/models/test_boost_suite.py#L40) — Blocked holdout.
  - Inputs/setup: `state = SimpleNamespace(ratings=SimpleNamespace(season=lab.SEASONS[-1]))`, `data = (None, pd.DataFrame({'season': [lab.LOCKED]}), '', None, state)`.
  - Expected behavior: `self.assertRaises(ValueError, cold.fit, data, 'margin', 'prior', suite.pipeline('CatBoost', 'margin'))`.

**BoosterTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(READY, 'Install requirements-boosting.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`BoosterTests::test_all_backends`](../../tests/models/test_boost_suite.py#L49) — All backends.
  - Inputs/setup: `rng = np.random.default_rng(52)`, `X = pd.DataFrame(rng.normal(size=(120, 4)), columns=list('abcd'))`, `self.subTest(family=family, target=target)`.
  - Expected behavior: `self.assertTrue(np.isfinite(p).all())`, `self.assertEqual(p.shape, (len(X),))`, `self.assertRaises(ValueError, lab.predict, estimator, target, X.iloc[:, ::-1])`, `self.assertTrue(((p >= 0) & (p <= 1)).all())`.
- [`BoosterTests::test_saved_run_reuse`](../../tests/models/test_boost_suite.py#L65) — Saved run reuse.
  - Inputs/setup: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `x['diff_rest_days'] = np.arange(len(y))`.
  - Expected behavior: `self.assertEqual(key, suite.save(f.root, model, oof, summary))`, `self.assertEqual(len(lab.read(f.root / lab.MASTER)['runs']), 1)`, `self.assertRaises(ValueError, suite.save, f.root, model, oof, summary)`.

**DiagnosticTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`DiagnosticTests::test_aggregates_bound_to_run`](../../tests/models/test_boost_suite.py#L85) — Aggregates bound to run.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `board = pd.DataFrame(dict(model=['XGBoost'], run_id=['abc']))`.
  - Expected behavior: `self.assertRaises(ValueError, suite.collect_diagnostics, root, results)`, `self.assertEqual(row['importance'][0]['group'], 'elo')`, `self.assertEqual(row['timing']['batch_rows'], 256)`.

### [test_cold_start.py](../../tests/models/test_cold_start.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_cold_start.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**ColdTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `x['home_history_games'] = 0`, `self.g = y.assign(home_team_id='A', away_team_id='B')`, `state = cold.History()`, `self.data = (x, y, fp, cold.replay(self.g, y, state), state)`; [complete setup](../../tests/models/test_cold_start.py#L15).

- [`ColdTests::test_same_day_scores_hidden`](../../tests/models/test_cold_start.py#L26) — Same day scores hidden.
  - Inputs/setup: `changed = y.copy()`, `changed.loc[y.index[0], ['total', 'margin', 'home_win']] = [241, 21, 1]`, `new = cold.replay(self.g, changed, cold.History())`.
  - Expected behavior: `pd.testing.assert_frame_equal(new.iloc[:2], extra.iloc[:2])`, `self.assertNotEqual(new.league_level.iloc[2], extra.league_level.iloc[2])`, `self.assertNotEqual(new.elo_gap.iloc[2], extra.elo_gap.iloc[2])`.
- [`ColdTests::test_season_prior`](../../tests/models/test_cold_start.py#L35) — Season prior.
  - Inputs/setup: `state = cold.History()`, `(row, _) = state.quote('A', 'B')`.
  - Expected behavior: `self.assertEqual(row['league_level'], 110)`, `self.assertEqual(row['strength_gap'], 20)`, `self.assertEqual(row['early5'], 1)`, `self.assertEqual(state.estimate('C'), (0, 0, 110, 0))`.
- [`ColdTests::test_compare_reuse_and_reload`](../../tests/models/test_cold_start.py#L46) — Compare reuse and reload.
  - Inputs/setup: `args = (self.root, self.data, 'total', ridge.pipeline())`, `(first, _, _) = cold.compare(*args)`, `(second, _, _) = cold.compare(*args)`.
  - Expected behavior: `self.assertEqual(list(first.run_id), list(second.run_id))`, `np.testing.assert_allclose(lab.infer(key, frame, self.root), 201)`, `self.assertRaises(ValueError, lab.infer, key, frame.assign(game_date=state.ratings.through), self.root)`, `self.assertEqual(len(lab.read(self.root / lab.MASTER)['runs']), 7)`.
- [`ColdTests::test_holdout_blocked`](../../tests/models/test_cold_start.py#L60) — Holdout blocked.
  - Inputs/setup: `bad = (x, y.assign(season=lab.LOCKED), fp, extra, state)`.
  - Expected behavior: `self.assertRaises(ValueError, cold.fit, bad, 'margin', 'prior', ridge.pipeline())`.
- [`ColdTests::test_synthetic_selected_refit`](../../tests/models/test_cold_start.py#L65) — Synthetic selected refit.
  - Inputs/setup: `(model, oof, summary) = cold.fit(self.data, 'total', 'prior', ridge.pipeline())`, `key = lab.register('fixture', model, oof, summary, root=self.root)`, `(hx, hy) = (x.iloc[:2].copy(), y.iloc[:2].copy())`.
  - Expected behavior: `self.assertRaises(ValueError, final.evaluate_selected, key, root=self.root)`, `self.assertEqual(result['games'], 2)`, `self.assertEqual(saved.state.ratings.season, lab.LOCKED)`, `self.assertEqual(saved.pipeline.named_steps['scale'].n_samples_seen_, 10)`.

### [test_elo.py](../../tests/models/test_elo.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_elo.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**EloTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `fixture = fixtures.ExperimentFixture()`, `(self.x, self.y, self.fp) = lab.development(self.root)`, `self.frame = self.y.assign(home_team_id='A', away_team_id='B')`; [complete setup](../../tests/models/test_elo.py#L16).

- [`EloTests::test_same_date_and_later_changes`](../../tests/models/test_elo.py#L24) — Same date and later changes.
  - Inputs/setup: `a = self.frame.iloc[:4].copy()`, `b = a.copy()`, `b.iloc[0, b.columns.get_loc('home_win')] = 1`.
  - Expected behavior: `np.testing.assert_allclose(first.prediction.iloc[:2], expected)`, `np.testing.assert_allclose(second.prediction.iloc[:2], expected)`, `self.assertGreater(second.prediction.iloc[2], first.prediction.iloc[2])`, `pd.testing.assert_frame_equal(first, elo.replay(a.iloc[::-1], elo.Elo()).loc[a.index])`.
- [`EloTests::test_regression_and_zero_sum`](../../tests/models/test_elo.py#L36) — Regression and zero sum.
  - Inputs/setup: `state = elo.Elo()`, `trace = elo.replay(self.frame.iloc[:1], state)`.
  - Expected behavior: `self.assertAlmostEqual(sum(state.ratings.values()), 3000)`, `self.assertAlmostEqual(state.ratings['A'], 1500 - 20 * trace.prediction.iloc[0])`, `self.assertAlmostEqual(state.ratings['A'], 1500 - 15 * trace.prediction.iloc[0])`, `self.assertRaises(ValueError, state.start, '2009-10')`.
- [`EloTests::test_scope_and_replay_cutoff`](../../tests/models/test_elo.py#L45) — Scope and replay cutoff.
  - Inputs/setup: `state = elo.Elo()`.
  - Expected behavior: `self.assertRaises(ValueError, elo.train, self.frame.assign(season='2025-26'), self.fp)`, `self.assertRaises(ValueError, elo.replay, self.frame, state)`, `self.assertRaises(ValueError, state.predict_proba, self.frame[elo.FIELDS].tail(1))`, `self.assertRaises(ValueError, state.quote, 'A', 'A')`.
- [`EloTests::test_compare_and_load`](../../tests/models/test_elo.py#L53) — Compare and load.
  - Inputs/setup: `run = lab.fit_experiment(DummyClassifier(strategy='prior'), 'home_win', ['home_history_games'], root=self.root)`, `ref = prior.save_once(*run, self.root)`, `(state, oof, summary, trace) = elo.train(self.frame, self.fp)`.
  - Expected behavior: `self.assertEqual(len(oof), 8)`, `self.assertEqual(elo.reference(self.root, self.frame, oof, self.fp)['run_id'], ref)`, `self.assertRaises(AssertionError, elo.reference, self.root, self.frame, oof.iloc[::-1], self.fp)`, `self.assertEqual(key, prior.save_once(state, oof, summary, self.root, name=elo.NAME))`, `np.testing.assert_allclose(lab.infer(key, future, self.root), state.predict_proba(future)[:, 1])`; 2 further assertion(s) in source.
- [`EloTests::test_source_alignment`](../../tests/models/test_elo.py#L69) — Source alignment.
  - Inputs/setup: `g = self.frame.assign(game_id=self.frame.index, season_id='nba:season:' + self.y.season, game_type='regular_season', home_score=100 + self.y.mar…`.
  - Expected behavior: `self.assertEqual(len(elo.fixtures(g, self.y)), len(g))`, `self.assertRaises(ValueError, elo.fixtures, g.assign(home_score=87), self.y)`.

### [test_extra_trees.py](../../tests/models/test_extra_trees.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_extra_trees.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**ExtraTreesTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ExtraTreesTests::test_matched_configuration`](../../tests/models/test_extra_trees.py#L15) — Matched configuration.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError, et.pipeline, 'unknown')`, `self.assertFalse(tree.bootstrap)`, `self.assertEqual(getattr(tree, field), getattr(base, field))`.
- [`ExtraTreesTests::test_early_cutoff_and_alignment`](../../tests/models/test_extra_trees.py#L24) — Early cutoff and alignment.
  - Inputs/setup: `x = pd.DataFrame(dict(home_history_games=[9, 12, 10], away_history_games=[10, 4, 10]))`, `ref = pd.DataFrame(dict(actual=[100, 100, 100], prediction=[105, 105, 105], season=['A', 'B', 'B']))`, `refs = (('a', ref), ('b', ref))`.
  - Expected behavior: `self.assertEqual(table.games.sum(), 2)`, `self.assertEqual(list(table['Extra Trees gain']), [4, -3])`, `self.assertRaises(AssertionError, et.frames, refs, pred.iloc[::-1])`.
- [`ExtraTreesTests::test_separate_artifacts`](../../tests/models/test_extra_trees.py#L35) — Separate artifacts.
  - Inputs/setup: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `state = cold.History()`.
  - Expected behavior: `self.assertRaises(ValueError, et.controls, f.root, data, 'total')`, `self.assertRaises(ValueError, rf.run, *args)`, `self.assertEqual(key, rf.run(*args, forest_control=b)[2]['run_id'])`, `self.assertEqual(len(lab.read(f.root / lab.MASTER)['runs']), 3)`, `self.assertEqual((row['reference_id'], row['forest_id']), (a[0], b[0]))`; 1 further assertion(s) in source.

### [test_forest_baseline.py](../../tests/models/test_forest_baseline.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_forest_baseline.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**ForestTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `x['home_history_games'] = 0`, `state = cold.History()`, `extra = cold.replay(y.assign(home_team_id='A', away_team_id='B'), y, state)`, `self.data = (x, y, fp, extra, state)`; [complete setup](../../tests/models/test_forest_baseline.py#L15).

- [`ForestTests::test_calibration_endpoints`](../../tests/models/test_forest_baseline.py#L26) — Calibration endpoints.
  - Inputs/setup: `frame = pd.DataFrame(dict(actual=[0, 1, 0, 1], prediction=[0.0, 0.25, 0.25, 1.0]))`, `(table, ece) = rf.reliability(frame)`.
  - Expected behavior: `self.assertEqual(table.games.sum(), 4)`, `self.assertAlmostEqual(ece, 12.5)`.
- [`ForestTests::test_paired_scores_and_holdout`](../../tests/models/test_forest_baseline.py#L32) — Paired scores and holdout.
  - Inputs/setup: `pipe = rf.pipeline(t).set_params(forest__n_estimators=3, forest__min_samples_leaf=1)`, `(model, oof, info) = cold.fit(self.data, t, 'prior', pipe)`, `(_, season, _) = rf.comparison(x, t, oof, oof)`.
  - Expected behavior: `self.assertEqual(info['window'], 5 if t == 'total' else None)`, `self.assertTrue(season.gain.eq(0).all())`, `self.assertRaises(AssertionError, rf.comparison, x, t, oof, oof.iloc[::-1])`, `self.assertRaises(ValueError, cold.fit, bad, t, 'prior', pipe)`, `self.assertEqual(len(rf.importance(model)), len(model.pipeline[:-1].get_feature_names_out()))`.
- [`ForestTests::test_reference_and_reuse`](../../tests/models/test_forest_baseline.py#L45) — Reference and reuse.
  - Inputs/setup: `linear = cold.fit(self.data, 'total', 'prior', ridge.pipeline())`, `parent = lab.register('cold-total-prior-v1', *linear, root=self.root)`, `ref = rf.reference(self.root, self.data, 'total')`.
  - Expected behavior: `self.assertRaises(ValueError, rf.reference, self.root, self.data, 'total')`, `self.assertEqual(ref[0], parent)`, `self.assertEqual(rf.run(*args)[2]['run_id'], key)`, `self.assertEqual(len(lab.read(self.root / lab.MASTER)['runs']), 2)`, `np.testing.assert_allclose(lab.infer(key, sample, self.root), model.predict(sample))`.

### [test_hist_baseline.py](../../tests/models/test_hist_baseline.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_hist_baseline.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**HistogramTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `x['home_history_games'] = 0`, `state = cold.History()`, `extra = cold.replay(y.assign(home_team_id='A', away_team_id='B'), y, state)`, `self.data = (x, y, fp, extra, state)`; [complete setup](../../tests/models/test_hist_baseline.py#L18).

- [`HistogramTests::test_fixed_fit_and_replay`](../../tests/models/test_hist_baseline.py#L29) — Fixed fit and replay.
  - Inputs/setup: `bad = oof.assign(prediction=oof.prediction + 1)`, `ranking = hgb.importance(self.data, target, pipe, oof, repeats=1)`, `pipe = hgb.pipeline(target).set_params(boost__max_iter=3)`.
  - Expected behavior: `self.assertRaises(AssertionError, hgb.importance, self.data, target, pipe, bad)`, `self.assertEqual(ranking['columns'].sum(), len(summary['model_columns']))`, `self.assertFalse(pipe.named_steps['boost'].early_stopping)`, `self.assertEqual(summary['window'], 5 if target == 'total' else None)`, `self.assertEqual(model.pipeline.named_steps['boost'].n_iter_, 3)`; 1 further assertion(s) in source.
- [`HistogramTests::test_early_games_and_alignment`](../../tests/models/test_hist_baseline.py#L45) — Early games and alignment.
  - Inputs/setup: `x = pd.DataFrame(dict(home_history_games=[10, 6, 12], away_history_games=[8, 10, 10]))`, `ref = pd.DataFrame(dict(actual=[200, 210, 210], prediction=[201, 210, 210], season=['A'] * 3))`, `refs = {'Linear': ('a', ref)}`.
  - Expected behavior: `self.assertEqual(list(early.games), [2, 2])`, `self.assertAlmostEqual(seasons.iloc[0]['gain vs linear'], 1 / 3)`, `self.assertRaises(AssertionError, hgb.frames, refs, pred.iloc[::-1])`.
- [`HistogramTests::test_registration_and_reuse`](../../tests/models/test_hist_baseline.py#L55) — Registration and reuse.
  - Inputs/setup: `(root, data) = (self.root, self.data)`, `task = 'total'`, `a = rf.reference(root, data, task)`.
  - Expected behavior: `self.assertRaises(ValueError, hgb.controls, root, data, task)`, `self.assertEqual(hgb.run(*args)[2]['run_id'], key)`, `self.assertEqual(len(lab.read(root / lab.MASTER)['runs']), 4)`, `np.testing.assert_allclose(lab.infer(key, frame, root), model.predict(frame))`.

### [test_home_benchmark.py](../../tests/models/test_home_benchmark.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_home_benchmark.py`.

Module dependencies: `import unittest`, `from unittest.mock import patch`, `from tests import fixtures`.

**HomeTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `fixture = fixtures.ExperimentFixture()`, `(self.x, self.y, self.fp) = lab.development(self.root)`, `self.y.loc[self.y.season.isin(lab.SEASONS[:6]), 'home_win'] = 1`, `self.y.loc[self.y.season == '2021-22', 'home_win'] = 0`, `patch.object(lab, 'development', return_value=(self.x, self.y, self.fp))`, `self.run_data = lab.fit_experiment(DummyClassifier(strategy='prior'), 'home_win', ['home_history_games'], root=self.root)`; [complete setup](../../tests/models/test_home_benchmark.py#L16).

- [`HomeTests::test_prior_recomputed_each_season`](../../tests/models/test_home_benchmark.py#L28) — Prior recomputed each season.
  - Inputs/setup: `(folds, pooled) = bench.evaluate(self.y, oof, summary)`.
  - Expected behavior: `self.assertAlmostEqual(folds.forecast.iloc[0], 21 / 30)`, `self.assertAlmostEqual(folds.forecast.iloc[1], 21 / 32)`, `self.assertEqual(pooled.brier.iloc[0], 0.25)`, `self.assertAlmostEqual(model.class_prior_[1], self.y.home_win.mean())`.
- [`HomeTests::test_leaked_prior_rejected`](../../tests/models/test_home_benchmark.py#L36) — Leaked prior rejected.
  - Inputs/setup: `oof['prediction'] = self.y.home_win.mean()`.
  - Expected behavior: `self.assertRaises(AssertionError, bench.evaluate, self.y, oof, summary)`.
- [`HomeTests::test_register_twice_reload_and_tamper`](../../tests/models/test_home_benchmark.py#L41) — Register twice reload and tamper.
  - Inputs/setup: `key = bench.save_once(*self.run_data, self.root)`, `frame = pd.DataFrame({'home_history_games': [0, 2, 81]})`.
  - Expected behavior: `self.assertEqual(key, bench.save_once(*self.run_data, self.root))`, `np.testing.assert_allclose(lab.infer(key, frame, self.root), self.y.home_win.mean())`, `self.assertEqual(len(lab.read(self.root / lab.MASTER)['runs']), 1)`, `self.assertRaises(ValueError, bench.save_once, *self.run_data, self.root)`.

### [test_logistic.py](../../tests/models/test_logistic.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_logistic.py`.

Module dependencies: `import unittest`, `from unittest.mock import patch`, `from tests import fixtures`.

**LogisticTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `fixture = fixtures.ExperimentFixture()`, `(self.x, self.y, self.fp) = lab.development(self.root)`; [complete setup](../../tests/models/test_logistic.py#L17).

- [`LogisticTests::test_features_and_roundtrip`](../../tests/models/test_logistic.py#L30) — Features and roundtrip.
  - Inputs/setup: `(model, oof, summary) = self.train()`, `key = prior.save_once(model, oof, summary, self.root, name=logit.NAME)`.
  - Expected behavior: `self.assertEqual(len(set(logit.FEATURES)), 35)`, `self.assertTrue(all((k.startswith('diff_') and k in self.x for k in logit.FEATURES)))`, `np.testing.assert_allclose(lab.infer(key, sample, self.root), model.predict_proba(sample)[:, 1])`, `self.assertTrue(np.isfinite(oof.prediction).all())`.
- [`LogisticTests::test_fold_preprocessing`](../../tests/models/test_logistic.py#L39) — Fold preprocessing.
  - Inputs/setup: `(_, oof, _) = self.train()`, `(season, train, valid) = next(lab.splits(self.y))`, `model = logit.pipeline().fit(x.loc[train], self.y.loc[train, 'home_win'])`.
  - Expected behavior: `np.testing.assert_allclose(model.predict_proba(x.loc[valid])[:, 1], oof.loc[valid].prediction)`, `np.testing.assert_allclose(self.train()[1].loc[valid].prediction, oof.loc[valid].prediction)`.
- [`LogisticTests::test_matched_runs`](../../tests/models/test_logistic.py#L48) — Matched runs.
  - Inputs/setup: `run = lab.fit_experiment(DummyClassifier(strategy='prior'), 'home_win', ['home_history_games'], root=self.root)`, `(_, oof, summary) = self.train()`, `(model, scores, meta, _) = elo.train(self.y.assign(home_team_id='A', away_team_id='B'), self.fp)`.
  - Expected behavior: `self.assertRaises(ValueError, logit.matched, self.root, self.y, oof, summary)`, `self.assertEqual(ids[1], key)`, `self.assertEqual(logit.compare(oof, p).shape[0], 3)`, `self.assertRaises(ValueError, logit.compare, oof, p.iloc[::-1])`.
- [`LogisticTests::test_history_bands`](../../tests/models/test_logistic.py#L63) — History bands.
  - Inputs/setup: `x = pd.DataFrame(dict(home_history_games=[0, 5, 16, 25], away_history_games=[7, 8, 10, 20]))`.
  - Expected behavior: `self.assertEqual(list(logit.history_band(x, x.index)), ['0–4', '5–9', '10–19', '20+'])`.

### [test_logistic_elo.py](../../tests/models/test_logistic_elo.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_logistic_elo.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**HybridTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `fixture = fixtures.ExperimentFixture()`, `(self.x, self.y, self.fp) = lab.development(self.root)`, `self.games = self.y.assign(home_team_id='A', away_team_id='B')`, `self.state = elo.Elo()`, `self.trace = elo.replay(self.games, self.state)`; [complete setup](../../tests/models/test_logistic_elo.py#L16).

- [`HybridTests::test_one_added_predictor`](../../tests/models/test_logistic_elo.py#L26) — One added predictor.
  - Inputs/setup: `matrix = hybrid.design(self.x, self.trace)`.
  - Expected behavior: `self.assertEqual(list(matrix), list(logit.FEATURES) + [hybrid.GAP])`, `self.assertEqual(len(matrix.columns), 36)`, `self.assertRaises(ValueError, hybrid.design, self.x, self.trace.iloc[::-1])`.
- [`HybridTests::test_evening_results_do_not_change_same_day_inputs`](../../tests/models/test_logistic_elo.py#L32) — Evening results do not change same day inputs.
  - Inputs/setup: `games = self.games.copy()`, `games.iloc[0, games.columns.get_loc('home_win')] = 1`, `new = hybrid.design(self.x, elo.replay(games, elo.Elo()))`.
  - Expected behavior: `pd.testing.assert_frame_equal(old.iloc[:2], new.iloc[:2])`, `self.assertNotEqual(old[hybrid.GAP].iloc[2], new[hybrid.GAP].iloc[2])`.
- [`HybridTests::test_holdout_blocked`](../../tests/models/test_logistic_elo.py#L40) — Holdout blocked.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertRaises(ValueError) when hybrid.train(logit.pipeline(), self.x, self.y.assign(season='2025-26'), self.fp, self.trace, self.state)`.
- [`HybridTests::test_reload_and_rollover`](../../tests/models/test_logistic_elo.py#L45) — Reload and rollover.
  - Inputs/setup: `(model, oof, summary) = hybrid.train(logit.pipeline(), self.x, self.y, self.fp, self.trace, self.state)`, `key = prior.save_once(model, oof, summary, self.root, name=hybrid.NAME)`.
  - Expected behavior: `np.testing.assert_allclose(lab.infer(key, sample, self.root), expected)`, `self.assertRaises(ValueError, model.predict_proba, sample.assign(game_date='2024-01-01'))`, `self.assertRaises(ValueError, model.predict_proba, sample.assign(home_team_id='unknown'))`.

### [test_ridge_baseline.py](../../tests/models/test_ridge_baseline.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_ridge_baseline.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**RidgeTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `fixture = fixtures.ExperimentFixture()`, `(self.x, self.y, _) = lab.development(self.root)`, `(self.model, self.oof, self.summary) = lab.fit_experiment(ridge.pipeline(), 'margin', list(logistic.FEATURES), root=self.root)`; [complete setup](../../tests/models/test_ridge_baseline.py#L14).

- [`RidgeTests::test_reference_cutoff`](../../tests/models/test_ridge_baseline.py#L23) — Reference cutoff.
  - Inputs/setup: `(season, train, valid) = next(iter(lab.splits(self.y)))`, `self.y.loc[train, 'margin'] = 3`, `self.y.loc[train[0], 'margin'] = 33`.
  - Expected behavior: `self.assertTrue(refs.loc[valid, 'median'].eq(3).all())`, `self.assertTrue(refs.loc[valid, 'mean'].eq(3 + 30 / len(train)).all())`, `self.assertRaises(AssertionError) when ridge.references(self.y, self.oof.iloc[::-1], 'margin')`.
- [`RidgeTests::test_margin_scores`](../../tests/models/test_ridge_baseline.py#L33) — Margin scores.
  - Inputs/setup: `preds = ridge.references(self.y, self.oof, 'margin')`, `scores = ridge.compare(self.oof, preds, 'margin')`.
  - Expected behavior: `self.assertEqual(scores.loc['median', 'mae'], 1)`, `self.assertEqual(scores.loc['mean', 'winner_accuracy'], 0.5)`, `self.assertEqual(scores.loc['ridge', 'rmse'], self.summary['pooled']['rmse'])`.
- [`RidgeTests::test_reuse_and_integrity`](../../tests/models/test_ridge_baseline.py#L40) — Reuse and integrity.
  - Inputs/setup: `args = (self.model, self.oof, self.summary, self.root)`, `key = ridge.save_once(*args)`.
  - Expected behavior: `self.assertEqual(key, ridge.save_once(*args))`, `np.testing.assert_allclose(lab.infer(key, frame, self.root), self.model.predict(frame))`, `self.assertRaisesRegex(ValueError, 'artifact changed') when ridge.save_once(*args)`.

### [test_ridge_total.py](../../tests/models/test_ridge_total.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_ridge_total.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**TotalTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(self.x, self.y, _) = lab.development(f.root)`, `(self.model, self.oof, self.summary) = lab.fit_experiment(ridge.pipeline(), 'total', list(ridge.TOTAL_FEATURES), root=f.root)`; [complete setup](../../tests/models/test_ridge_total.py#L14).

- [`TotalTests::test_prior_dates_only`](../../tests/models/test_ridge_total.py#L23) — Prior dates only.
  - Inputs/setup: `(_, train, valid) = next(iter(lab.splits(self.y)))`, `self.y.loc[train[-2:], 'total'] = 208`, `self.y.loc[valid, 'total'], self.oof.loc[valid, 'actual'] = [215, 229]`.
  - Expected behavior: `self.assertEqual(forecasts(), [208, 208])`, `self.assertEqual(forecasts(), [208, 215])`.
- [`TotalTests::test_total_registration`](../../tests/models/test_ridge_total.py#L33) — Total registration.
  - Inputs/setup: `refs = ridge.total_references(self.y, self.oof)`, `scores = ridge.compare(self.oof, refs, 'total')`, `key = ridge.save_once(self.model, self.oof, self.summary, self.root)`.
  - Expected behavior: `self.assertNotIn('winner_accuracy', scores)`, `self.assertEqual(record['target'], 'total')`, `self.assertEqual(record['name'], 'ridge-total-levels-v1')`, `np.testing.assert_allclose(lab.infer(key, self.x[record['features']], self.root), 201)`.

### [test_training_windows.py](../../tests/models/test_training_windows.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_training_windows.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**WindowTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(x, y, fp) = lab.development(f.root)`, `x['home_history_games'] = 0`, `state = elo.Elo()`, `trace = elo.replay(y.assign(home_team_id='A', away_team_id='B'), state)`, `self.data = (x, y, fp, trace, state)`; [complete setup](../../tests/models/test_training_windows.py#L13).

- [`WindowTests::test_fit_and_advance`](../../tests/models/test_training_windows.py#L24) — Fit and advance.
  - Inputs/setup: `hy = y.tail(2).assign(season=lab.LOCKED).rename(index=lambda s: 'h' + s)`, `(_, oof, info) = windows.fit(self.data, target, 3)`.
  - Expected behavior: `self.assertEqual(list(hybrid.refit_index(y, hy, 3)), list(y.tail(4).index) + list(hy.index))`, `self.assertEqual(len(hybrid.refit_index(y, hy, None)), 40)`, `self.assertRaises(ValueError, hybrid.refit_index, y, hy, 2)`, `self.assertEqual(len(oof), 8)`, `self.assertEqual(info['training_seasons'], list(lab.SEASONS[-3:]))`; 1 further assertion(s) in source.
- [`WindowTests::test_matched_reuse`](../../tests/models/test_training_windows.py#L36) — Matched reuse.
  - Inputs/setup: `(first, seasons, bands) = windows.compare(self.data, 'total', self.root)`, `(second, _, _) = windows.compare(self.data, 'total', self.root)`.
  - Expected behavior: `self.assertEqual(list(first.run_id), list(second.run_id))`, `self.assertEqual(len(seasons), 20)`, `self.assertEqual(bands.games.sum(), 40)`, `self.assertEqual(len(rows), 5)`, `self.assertTrue(all((r['parent'] == first.loc['all', 'run_id'] for r in rows if r['window'])))`; 1 further assertion(s) in source.
- [`WindowTests::test_reject_holdout`](../../tests/models/test_training_windows.py#L50) — Reject holdout.
  - Inputs/setup: `bad = (x, y.assign(season=lab.LOCKED), fp, trace, state)`.
  - Expected behavior: `self.assertRaises(ValueError, windows.fit, bad, target, 5)`.

## Monitoring

Synthetic operational capture and retrospective chronology, no live forecasting.

### [test_current_season.py](../../tests/monitoring/test_current_season.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_current_season.py`.

Module dependencies: `import importlib.util`, `import unittest`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `from unittest.mock import Mock, patch`, `from research_data import Hub, CheckError`, `from tests import fixtures`.

**LiveScopeTests** — base: `unittest.TestCase`; class guard/patch: —.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`LiveScopeTests::test_explicit_live_scope`](../../tests/monitoring/test_current_season.py#L12) — Explicit live scope.
  - Inputs/setup: `hub = Mock(schemas={'games': [], 'team-box-scores': [], 'team-features': [], 'regular-team-games': []})`.
  - Expected behavior: `self.assertRaises(CheckError, Hub.live_replay_export, hub, 'games', '2025-26')`, `self.assertRaises(CheckError, Hub.live_replay_export, hub, 'player-features', '2026-27')`, `self.assertRaises(CheckError, Hub.live_replay_export, hub, 'games', '2026-27')`, `self.assertRaises(CheckError, Hub.live_replay_export, hub, 'team-box-scores', '2026-27')`, `self.assertIn('game_type=regular_season', hub._download.call_args.args[0])`; 1 further assertion(s) in source.

**CurrentSeasonTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `(games, boxes, players, native) = ([], [], [], [])`, `(g, b, p, n) = map(pd.DataFrame, [games, boxes, players, native])`, `(f, _) = replay(g, b, p, c.LIVE, live=True)`, `f = f.rename_axis(['canonical_game_id', 'canonical_team_id']).reset_index()`, `f['game_date'] = f.canonical_game_id.map(g.set_index('game_id').game_date)`, `f['game_type'] = 'regular_season'`, `f['definition_version'] = 'historical-features-v1'`; [complete setup](../../tests/monitoring/test_current_season.py#L33).

- [`CurrentSeasonTests::test_audited_prefix`](../../tests/monitoring/test_current_season.py#L87) — Audited prefix.
  - Inputs/setup: `(x, y, g, audit) = self.inputs()`.
  - Expected behavior: `self.assertEqual((len(x), len(y), len(g)), (46, 46, 46))`, `self.assertEqual(list(x), self.schema)`, `self.assertEqual(audit['native_score_pairs'], 92)`, `self.assertEqual(audit['hub_mismatches'], {})`, `self.assertLess(y.game_date.max(), pd.Timestamp(self.before))`.
- [`CurrentSeasonTests::test_missing_canonical_game_ids`](../../tests/monitoring/test_current_season.py#L95) — Missing canonical game ids.
  - Inputs/setup: `(expected_x, expected_y, expected_g, _) = self.inputs()`, `(x, y, g, audit) = self.inputs()`, `frame['canonical_game_id'] = None`.
  - Expected behavior: `pd.testing.assert_frame_equal(x, expected_x)`, `pd.testing.assert_frame_equal(y, expected_y)`, `pd.testing.assert_frame_equal(g, expected_g)`, `self.assertEqual(audit['hub_mismatches'], {})`, `self.assertTrue(frame['canonical_game_id'].isna().all())`.
- [`CurrentSeasonTests::test_conflicting_canonical_game_id`](../../tests/monitoring/test_current_season.py#L115) — Conflicting canonical game id.
  - Inputs/setup: `self.subTest(table=table)`, `frame.loc[0, 'canonical_game_id'] = 'nba:game:0099999999'`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Conflicting canonical IDs') when self.inputs()`.
- [`CurrentSeasonTests::test_invalid_native_game_id`](../../tests/monitoring/test_current_season.py#L133) — Invalid native game id.
  - Inputs/setup: `self.raw['regular-team-games'].loc[0, 'GAME_ID'] = '123'`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Invalid native game IDs') when self.inputs()`.
- [`CurrentSeasonTests::test_operational_game_coverage_mismatch`](../../tests/monitoring/test_current_season.py#L141) — Operational game coverage mismatch.
  - Inputs/setup: `self.raw['regular-player-games'] = frame.loc[frame['GAME_ID'].ne(game_id)].copy()`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Operational game coverage mismatch') when self.inputs()`.
- [`CurrentSeasonTests::test_source_mismatch`](../../tests/monitoring/test_current_season.py#L154) — Source mismatch.
  - Inputs/setup: `self.raw['regular-team-games'].loc[0, 'canonical_team_id'] = 'nba:team:999'`.
  - Expected behavior: `self.assertRaises(ValueError) when self.inputs()`.
- [`CurrentSeasonTests::test_raw_score_change_detected`](../../tests/monitoring/test_current_season.py#L159) — Raw score change detected.
  - Inputs/setup: `self.raw['regular-team-games'].loc[0, 'PTS'] = '99'`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Independent current-season replay mismatch') when self.inputs()`.
- [`CurrentSeasonTests::test_missing_payload_rebound_fails`](../../tests/monitoring/test_current_season.py#L164) — Missing payload rebound fails.
  - Inputs/setup: `self.raw['regular-team-games'].loc[0, 'payload_json'] = '{"MATCHUP":"A vs. B"}'`.
  - Expected behavior: `self.assertRaisesRegex(ValueError, 'Missing or invalid OREB') when self.inputs()`.
- [`CurrentSeasonTests::test_neutral_site_resolver`](../../tests/monitoring/test_current_season.py#L169) — Neutral site resolver.
  - Inputs/setup: `frame = self.raw['regular-team-games'].iloc[:2].copy()`, `frame['GAME_ID'] = '0022600189'`, `frame['canonical_game_id'] = 'nba:game:0022600189'`.
  - Expected behavior: `self.assertEqual(g.home_team_id.iloc[0], 'nba:team:1610612754')`, `self.assertTrue(g.neutral_site.iloc[0])`.
- [`CurrentSeasonTests::test_capture_operational_only`](../../tests/monitoring/test_current_season.py#L181) — Capture operational only.
  - Inputs/setup: `hub = Mock(schemas={k: [(col, 'fixture') for col in v] for k, v in self.raw.items()})`, `TemporaryDirectory()`, `patch.object(c, 'candidate')`.
  - Expected behavior: `self.assertEqual(meta, cached)`, `self.assertEqual(set(frames), set(c.TABLES))`, `self.assertEqual([call.args[0] for call in hub.live_replay_export.call_args_list], list(c.TABLES))`.
- [`CurrentSeasonTests::test_leaky_feature`](../../tests/monitoring/test_current_season.py#L192) — Leaky feature.
  - Inputs/setup: `f.loc[f.history_games.eq(5), 'last5_points'] = 999`.
  - Expected behavior: `self.assertRaises(ValueError) when self.inputs()`.
- [`CurrentSeasonTests::test_chronology_and_no_state_mutation`](../../tests/monitoring/test_current_season.py#L198) — Chronology and no state mutation.
  - Inputs/setup: `(x, y, g, _) = self.inputs()`, `model = dict(state=self.state, features=self.schema)`, `seen = []`.
  - Expected behavior: `self.assertEqual(len(seen), 23)`, `self.assertEqual(s.ratings.through, seen[-1][0])`, `self.assertEqual(self.state.ratings.through, '2026-04-12')`, `self.assertEqual(set(f.prediction_type), {'retrospective'})`, `self.assertEqual({v[0] for v in s.current.values()}, {23})`; 3 further assertion(s) in source.
- [`CurrentSeasonTests::test_receipt_tamper`](../../tests/monitoring/test_current_season.py#L219) — Receipt tamper.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `context = {'version': 'test'}`.
  - Expected behavior: `self.assertEqual(c.verify_receipt(root, receipt), folder)`, `self.assertRaises(ValueError) when c.verify_receipt(root, receipt)`.
- [`CurrentSeasonTests::test_end_to_end_reports`](../../tests/monitoring/test_current_season.py#L238) — End to end reports.
  - Inputs/setup: `(models, rows) = ({}, {})`, `recipes = {'home_win': ('logistic', 'fade', ['Tuned Linear', 'HistGradientBoosting']), 'margin': ('ridge', 'fade', ['Linear', 'LightGBM']), 'tot…`, `package = dict(version='fixture', features=self.schema, state=self.state, models=models, rows=rows)`.
  - Expected behavior: `self.assertEqual(c.replay(root), receipt)`, `self.assertEqual(evaluation['games'], 46)`, `self.assertEqual(evaluation['reference']['games'], 46)`, `self.assertEqual(evaluation['slices']['early_0_9']['games'], 20)`, `self.assertEqual(evaluation['slices']['transition_10_19']['games'], 20)`; 6 further assertion(s) in source.

## Production

Synthetic frozen candidate/refit/readiness checks.

### [test_production_refit.py](../../tests/production/test_production_refit.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_production_refit.py`.

Module dependencies: `import unittest`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `from unittest.mock import patch`, `from tests import fixtures`.

**ProductionTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ProductionTests::test_review`](../../tests/production/test_production_refit.py#L15) — Review.
  - Inputs/setup: `e = dict(status='INVESTIGATE', predictions_sha256='same', failed=['champion_margin.mae'])`, `d = dict(selection=p.h.PIN, predictions_sha256='same', production_approved=False, mae=11.289, limit=11.25)`, `patch.object(p, 'REVIEWED', (p.h.digest_json(e), p.h.digest_json(d)))`.
  - Expected behavior: `self.assertFalse(outcome['deployment_approved'])`, `self.assertEqual(outcome['margin'], 'conditional')`, `self.assertRaises(ValueError) when p.decision(e, dict(d, limit=12))`.
- [`ProductionTests::test_slate`](../../tests/production/test_production_refit.py#L26) — Slate.
  - Inputs/setup: `state = p.cold.History()`, `state.ratings.through = '2026-04-01'`, `state.ratings.ratings = dict.fromkeys(state.current, 1500)`.
  - Expected behavior: `self.assertEqual(state.ratings.season, p.h.SEASON)`, `self.assertRaises(ValueError) when p.forecast(model, bad, games)`.
- [`ProductionTests::test_tamper_before_load`](../../tests/production/test_production_refit.py#L44) — Tamper before load.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(tmp)`, `patch.object(p.joblib, 'load')`.
  - Expected behavior: `loader.assert_not_called()`, `self.assertRaises(ValueError) when p.load(root, 'test')`.
- [`ProductionTests::test_boundary_rules`](../../tests/production/test_production_refit.py#L54) — Boundary rules.
  - Inputs/setup: `row = dict(history=n)`, `out = pd.DataFrame([row])`, `(row[role + 'home_score'], row[role + 'away_score']) = ((total + m) / 2, (total - m) / 2)`.
  - Expected behavior: `self.assertRaises(AssertionError) when p.verify_outputs(out.assign(champion_total=0), n)`.

## Reproducibility

Synthetic isolated workflow and comparison; no historical training.

### [test_reproducibility.py](../../tests/reproducibility/test_reproducibility.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_reproducibility.py`.

Module dependencies: `import json`, `import os`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `from unittest.mock import patch`, `import unittest`, `from tests import fixtures`, `from nba_prediction_lab.reproducibility import rebuild as r`, `from nba_prediction_lab.reproducibility.compare import compare, read, run_inventory`, `from nba_prediction_lab.execution.engine import file_hash`.

**ReproducibilityTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `self.a = fixtures.ExperimentFixture()`, `self.b = fixtures.ExperimentFixture()`, `meta = lab.read(manifest)`, `meta['timing_audit'] = 'synthetic'`, `audit = lab.read(f.audit)`, `audit['dataset_manifest_sha256'] = lab.digest(manifest)`, `key = lab.register('fixture', *f.fit(), root=f.root)`; [complete setup](../../tests/reproducibility/test_reproducibility.py#L17).

- [`ReproducibilityTests::test_fresh_ids_equivalent`](../../tests/reproducibility/test_reproducibility.py#L38) — Fresh ids equivalent.
  - Inputs/setup: `(a, b) = (run_inventory(self.a.root), run_inventory(self.b.root))`, `report = compare(self.a.root, self.b.root)`.
  - Expected behavior: `self.assertNotEqual(next(iter(a.values()))[0][0], next(iter(b.values()))[0][0])`, `self.assertEqual(report['status'], 'PASS')`, `self.assertEqual(report['counts'], {'features': 1, 'labels': 1, 'runs': 1, 'selection': 1})`.
- [`ReproducibilityTests::test_prediction_and_selection_difference`](../../tests/reproducibility/test_reproducibility.py#L45) — Prediction and selection difference.
  - Inputs/setup: `rows = run_inventory(self.b.root)`, `frame = pd.read_parquet(self.b.root / path)`, `frame.iloc[0, frame.columns.get_loc('prediction')] = 0.8`.
  - Expected behavior: `self.assertEqual(report['status'], 'FAIL')`, `self.assertEqual(report['counts']['runs'], 0)`, `self.assertEqual(report['counts']['selection'], 0)`.
- [`ReproducibilityTests::test_exact_label_difference`](../../tests/reproducibility/test_reproducibility.py#L63) — Exact label difference.
  - Inputs/setup: `frame = pd.read_parquet(p)`.
  - Expected behavior: `self.assertEqual(compare(self.a.root, self.b.root)['counts']['labels'], 0)`.
- [`ReproducibilityTests::test_preview_and_training_gate`](../../tests/reproducibility/test_reproducibility.py#L71) — Preview and training gate.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertIsNone(r.rebuild(self.a.root))`, `self.assertFalse((self.a.root / r.REBUILDS).exists())`, `self.assertRaises(PermissionError) when r.rebuild(self.a.root, execute=True)`.
- [`ReproducibilityTests::test_isolated_workflow_and_report`](../../tests/reproducibility/test_reproducibility.py#L77) — Isolated workflow and report.
  - Inputs/setup: `raw = 'data/hub-v1/synthetic/manifest.json'`, `patch.object(r, 'frozen_inputs', return_value=[raw])`, `patch('nba_prediction_lab.evaluation.holdout_replay.selected')`.
  - Expected behavior: `self.assertEqual(result['status'], 'PASS')`, `self.assertTrue((source / f'results/reproducibility/{name}.json').exists())`, `self.assertTrue(checkout.is_relative_to(source.resolve() / r.REBUILDS))`, `self.assertEqual((checkout / 'src/fixture.py').read_text(), '# synthetic source')`, `self.assertFalse((checkout / '.secrets').exists())`; 3 further assertion(s) in source.

## Research

Synthetic experiment, nested tuning, stacking, selection and scoring procedures.

### [test_delivery_a.py](../../tests/research/test_delivery_a.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_delivery_a.py`.

Module dependencies: `import importlib.util`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from unittest.mock import patch`, `from tests import fixtures`.

**TuningTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(READY, 'Install requirements-tuning.txt')`.
Class fixture: `f = fixtures.ExperimentFixture()`, `(self.x, self.y, self.fp) = lab.development(f.root)`, `self.x['diff_last10_margin'] = np.arange(len(self.y))`, `self.early = pd.Series(True, index=self.y.index)`; [complete setup](../../tests/research/test_delivery_a.py#L22).

- [`TuningTests::test_nested_boundaries`](../../tests/research/test_delivery_a.py#L32) — Nested boundaries.
  - Inputs/setup: `(train, valid) = core.split(self.y, outer, None)`, `inner = core.inner_seasons(outer)`, `(t, v) = core.split(self.y.loc[train], s, 7)`.
  - Expected behavior: `self.assertRaises(ValueError, core.split, self.y.assign(season=lab.LOCKED), None, None)`, `self.assertRaises(ValueError, core.split, self.y, lab.LOCKED, None)`, `self.assertEqual(len(inner), 3)`, `self.assertTrue(max(inner) < outer)`, `self.assertEqual(len(t), 14)`; 2 further assertion(s) in source.
- [`TuningTests::test_outer_labels_excluded`](../../tests/research/test_delivery_a.py#L46) — Outer labels excluded.
  - Inputs/setup: `args = ('Linear', 'margin', core.grid('margin')[0], study.OUTER[0])`, `original = core.evaluate(self.x[['diff_last10_margin']], self.y, self.early, *args)`, `changed = self.y.copy()`.
  - Expected behavior: `self.assertEqual(original, core.evaluate(self.x[['diff_last10_margin']], changed, self.early, *args))`.
- [`TuningTests::test_weights_and_grid`](../../tests/research/test_delivery_a.py#L53) — Weights and grid.
  - Inputs/setup: `s = pd.Series(['2019-20', '2022-23'])`, `w = core.weights(s, 3)`.
  - Expected behavior: `self.assertAlmostEqual(w[1] / w[0], 2)`, `self.assertAlmostEqual(w.mean(), 1)`, `np.testing.assert_array_equal(core.weights(s, 0), [1.0, 1.0])`, `self.assertEqual(core.features(['elo_gap', 'early5', 'noise'], 'margin', 'compact'), ['elo_gap', 'early5'])`, `self.assertEqual(len(core.grid(t)), 48)`; 1 further assertion(s) in source.
- [`TuningTests::test_interrupted_tpe`](../../tests/research/test_delivery_a.py#L65) — Interrupted tpe.
  - Inputs/setup: `ctx = {'task': list(core.TREES[0])}`, `count = 0`, `patch.object(core, 'TRIALS', 12)`.
  - Expected behavior: `self.assertRaises(RuntimeError, study.search, self.root, ctx, None, evaluate)`, `self.assertEqual(count, 13)`, `self.assertEqual(len(resumed), 12)`, `self.assertEqual(resumed, fresh)`, `self.assertEqual(study.search(self.root, ctx, None, None)[0], fresh)`.
- [`TuningTests::test_nested_persistence_and_refit`](../../tests/research/test_delivery_a.py#L86) — Nested persistence and refit.
  - Inputs/setup: `state = cold.History()`, `extra = cold.replay(self.y.assign(home_team_id='A', away_team_id='B'), self.y, state)`, `data = (self.x, self.y, self.fp, extra, state)`.
  - Expected behavior: `self.assertEqual(row, repeat)`, `self.assertEqual(len(lab.read(self.root / lab.MASTER)['runs']), 2)`, `self.assertEqual(saved['parent'], parent)`, `self.assertEqual(saved['window'], 7)`, `self.assertEqual(saved['stage'], 'tuned')`; 3 further assertion(s) in source.

**ScheduleTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(READY, 'Install requirements-tuning.txt')`.
Class fixture: No class-level setup; individual test constructs its inputs.

- [`ScheduleTests::test_budget_and_specialist`](../../tests/research/test_delivery_a.py#L118) — Budget and specialist.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual(sum((study.budget_for(f) for f, _, _ in core.TREES)), 176)`, `self.assertEqual(task, ('Random Forest', 'total', 'early'))`, `self.assertEqual(p['max_samples'], 0.7)`, `self.assertEqual(p['n_estimators'], 64)`.
- [`ScheduleTests::test_optuna_fixed_settings_survive_replay`](../../tests/research/test_delivery_a.py#L126) — Optuna fixed settings survive replay.
  - Inputs/setup: `TemporaryDirectory()`, `ctx = dict(task=list(core.TREES[-1]))`, `(trials, _) = study.search(Path(directory), ctx, study.OUTER[0], evaluate)`.
  - Expected behavior: `self.assertEqual(len(trials), 16)`, `self.assertTrue(all((t['params']['max_samples'] == 0.7 for t in trials)))`, `self.assertTrue(all(('max_samples' not in t['distributions'] for t in trials)))`.

### [test_delivery_b.py](../../tests/research/test_delivery_b.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_delivery_b.py`.

Module dependencies: `import unittest`, `from tempfile import TemporaryDirectory`, `from pathlib import Path`, `from tests import fixtures`.

**DeliveryB** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `rng = np.random.default_rng(42)`, `self.y = pd.DataFrame(dict(season=np.repeat(e.SEASONS, 32), game_date=pd.date_range('2021-01-01', periods=128), home_win=np.tile([0, 1], 64), ma…`, `self.x = pd.DataFrame({c: rng.random(128) for t in e.POOL for c in e.cols(t)})`, `self.x['history'] = np.tile([0, 9, 10, 20], 32)`, `self.x['b2b'] = 0`, `self.x['elo_probability'] = 0.56`; [complete setup](../../tests/research/test_delivery_b.py#L15).

- [`DeliveryB::test_only_earlier_labels`](../../tests/research/test_delivery_b.py#L26) — Only earlier labels.
  - Inputs/setup: `before = e.walk(self.x, self.y, e.WIN, method)`, `changed = self.y.copy()`, `after = e.walk(self.x, changed, e.WIN, method)`.
  - Expected behavior: `self.assertEqual(len(before), 96)`, `np.testing.assert_allclose(before.iloc[:32], after.iloc[:32])`.
- [`DeliveryB::test_boundaries`](../../tests/research/test_delivery_b.py#L35) — Boundaries.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `np.testing.assert_allclose(e.Ensemble('margin', m).share(self.x.iloc[:4]), expected)`.
- [`DeliveryB::test_holdout_and_overlap`](../../tests/research/test_delivery_b.py#L39) — Holdout and overlap.
  - Inputs/setup: `bad = self.y.copy()`.
  - Expected behavior: `self.assertRaises(ValueError) when list(e.splits(bad))`.
- [`DeliveryB::test_reject_changed_labels_and_ids`](../../tests/research/test_delivery_b.py#L46) — Reject changed labels and ids.
  - Inputs/setup: `frame = self.y.rename(columns={'margin': 'actual'}).assign(prediction=0.0)`.
  - Expected behavior: `self.assertRaises(ValueError) when e.aligned(frame.iloc[:-1], self.y, 'margin')`, `self.assertRaises(ValueError) when e.aligned(frame.assign(actual=1.0), self.y, 'margin')`.
- [`DeliveryB::test_gate_registry_and_reuse`](../../tests/research/test_delivery_b.py#L53) — Gate registry and reuse.
  - Inputs/setup: `TemporaryDirectory()`, `root = Path(folder)`, `context = dict(dataset='test', components={col: 'test-parent'})`.
  - Expected behavior: `self.assertEqual(e.persist(*args), key)`, `self.assertEqual(e.lab.read(root / e.lab.MASTER)['runs'][0]['stage'], 'ensemble')`, `np.testing.assert_allclose(e.lab.infer(key, self.x.loc[p.index], root), p)`.

### [test_delivery_c.py](../../tests/research/test_delivery_c.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_delivery_c.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**SelectionTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `rng = np.random.default_rng(85)`, `self.y = pd.DataFrame(dict(season=np.repeat(s.e.SEASONS, 80), game_date=pd.date_range('2021-01-01', periods=320), home_win=np.tile([1, 0], 160),…`, `self.X = pd.DataFrame({col: rng.random(320) for t in s.RECIPES for col in s.e.cols(t)})`, `self.X['history'] = np.tile([0, 9, 10, 20], 80)`; [complete setup](../../tests/research/test_delivery_c.py#L13).

- [`SelectionTests::test_future_labels`](../../tests/research/test_delivery_c.py#L21) — Future labels.
  - Inputs/setup: `altered = self.y.copy()`.
  - Expected behavior: `self.assertEqual(len(p), 160)`, `self.assertTrue(p.between(0, 1).all())`, `np.testing.assert_array_equal(p.iloc[:80], q.iloc[:80])`.
- [`SelectionTests::test_holdout`](../../tests/research/test_delivery_c.py#L31) — Holdout.
  - Inputs/setup: `self.y.loc[319, 'season'] = '2025-26'`.
  - Expected behavior: `self.assertRaises(ValueError) when s.evaluate(self.X, self.y, 'total', 'ridge', 'raw')`.
- [`SelectionTests::test_switch_and_widths`](../../tests/research/test_delivery_c.py#L36) — Switch and widths.
  - Inputs/setup: `(_, _, p, _, intervals) = s.evaluate(self.X, self.y, 'total', 'tuned-rf-ridge', 'raw')`.
  - Expected behavior: `np.testing.assert_allclose(p.iloc[:4], [self.X.loc[i, s.e.cols('total')[j]] for i, j in zip(range(80, 84), [3, 3, 2, 2])])`, `self.assertGreaterEqual(intervals['2022-23']['95']['radius'], intervals['2022-23']['80']['radius'])`, `self.assertEqual(intervals['2022-23'][level]['radius'], changed['2022-23'][level]['radius'])`, `self.assertNotEqual(intervals['2022-23'][level]['coverage'], changed['2022-23'][level]['coverage'])`.
- [`SelectionTests::test_reliability_edges`](../../tests/research/test_delivery_c.py#L48) — Reliability edges.
  - Inputs/setup: `d = s.reliability([0, 1], [0.0, 1.0])`.
  - Expected behavior: `self.assertEqual(d['ece'], 0)`, `self.assertEqual(len(d['bins']), 2)`.
- [`SelectionTests::test_paired_bounds`](../../tests/research/test_delivery_c.py#L53) — Paired bounds.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `np.testing.assert_allclose(s.bound(self.y, pd.Series(np.ones(len(self.y)))), [1, 1])`.
- [`SelectionTests::test_selection_guard`](../../tests/research/test_delivery_c.py#L56) — Selection guard.
  - Inputs/setup: `control = dict(target='margin', model='ridge', scores={'mae': 11}, ci=[0, 0], seasons={'a': 0, 'b': 0}, components=1)`, `other = dict(control, model='fade', scores={'mae': 10}, ci=[-0.1, 2], seasons={'a': 0.2, 'b': 1})`, `rows = [control, other]`.
  - Expected behavior: `self.assertEqual(s.decide(rows, 'margin')['champion'], 'ridge')`, `self.assertEqual(s.decide(rows, 'margin')['champion'], 'fade')`.

### [test_delivery_d.py](../../tests/research/test_delivery_d.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_delivery_d.py`.

Module dependencies: `import unittest`, `from tests import fixtures`.

**ScoreTests** — base: `unittest.TestCase`; class guard/patch: `unittest.skipUnless(fixtures.READY, 'Install requirements-modeling.txt')`.
Class fixture: `rng = np.random.default_rng(109)`, `self.y = pd.DataFrame(dict(game_date=pd.date_range('2021-01-01', periods=320), season=np.repeat(s.e.SEASONS, 80), home_win=np.tile([0, 1], 160),…`, `self.X = pd.DataFrame(dict(home_score=rng.uniform(100, 120, 320), away_score=rng.uniform(95, 115, 320), history=np.tile(np.arange(80), 4)))`; [complete setup](../../tests/research/test_delivery_d.py#L14).

- [`ScoreTests::test_reconstruction`](../../tests/research/test_delivery_d.py#L25) — Reconstruction.
  - Inputs/setup: `actual = s.derived(s.scores(self.y))`.
  - Expected behavior: `np.testing.assert_array_equal(actual.margin, self.y.margin)`, `np.testing.assert_array_equal(actual.total, self.y.total)`, `self.assertRaises(ValueError) when s.scores(self.y)`.
- [`ScoreTests::test_same_day_history`](../../tests/research/test_delivery_d.py#L33) — Same day history.
  - Inputs/setup: `y = self.y.iloc[:6].copy()`, `g = y[['season', 'game_date']].assign(home_team_id='a', away_team_id='b')`, `earlier = s.histories(g, y)`.
  - Expected behavior: `pd.testing.assert_frame_equal(earlier.iloc[:2], later.iloc[:2])`, `self.assertNotEqual(earlier.home_venue.iloc[2], later.home_venue.iloc[2])`.
- [`ScoreTests::test_past_errors_only`](../../tests/research/test_delivery_d.py#L43) — Past errors only.
  - Inputs/setup: `changed = self.y.copy()`.
  - Expected behavior: `pd.testing.assert_frame_equal(p.iloc[:80], q.iloc[:80])`, `self.assertFalse(p.iloc[-80:].equals(q.iloc[-80:]))`.
- [`ScoreTests::test_draws`](../../tests/research/test_delivery_d.py#L52) — Draws.
  - Inputs/setup: `model = sim.Simulation('conditional', 300).fit(self.X, s.scores(self.y))`, `p = model.predict(self.X.head())`.
  - Expected behavior: `pd.testing.assert_frame_equal(p, model.predict(self.X.head().iloc[::-1]).iloc[::-1])`, `np.testing.assert_allclose(p.home_score - p.away_score, p.margin)`, `np.testing.assert_allclose(p.home_score + p.away_score, p.total)`, `np.testing.assert_allclose(p.home_win + p.away_win, 1.0)`, `self.assertTrue((p.close + p.blowout <= 1).all())`; 1 further assertion(s) in source.
- [`ScoreTests::test_no_ties`](../../tests/research/test_delivery_d.py#L62) — No ties.
  - Inputs/setup: `points = sim.integer_scores(np.full((500, 2), 110.0), np.random.default_rng(2))`.
  - Expected behavior: `self.assertTrue(np.all(np.abs(points[:, 0] - points[:, 1]) == 1))`, `self.assertTrue((points[:, 0] > points[:, 1]).any())`, `self.assertTrue((points[:, 0] < points[:, 1]).any())`.
- [`ScoreTests::test_holdout`](../../tests/research/test_delivery_d.py#L68) — Holdout.
  - Inputs/setup: `self.y.loc[319, 'season'] = '2025-26'`.
  - Expected behavior: `self.assertRaises(ValueError) when sim.walk('normal', self.X, self.y, 10)`.
- [`ScoreTests::test_matched_rows`](../../tests/research/test_delivery_d.py#L73) — Matched rows.
  - Inputs/setup: `base = s.derived(self.X)`, `base[s.WIN] = 0.55`, `rows = review.compare(self.y, base, base, 'control')`.
  - Expected behavior: `self.assertEqual([r['games'] for r in rows], [320, 320, 320, 320, 160])`, `self.assertTrue(all((r['gain'] == 0 and (not r['candidate']) for r in rows)))`.
- [`ScoreTests::test_joint_and_separate`](../../tests/research/test_delivery_d.py#L81) — Joint and separate.
  - Inputs/setup: `X = self.X.rename(columns={'home_score': 'home_venue', 'away_score': 'away_venue'})`, `model = s.Direct(family).fit(X, s.scores(self.y))`.
  - Expected behavior: `self.assertEqual(model.predict(X).shape, (320, 2))`.

### [test_experiments.py](../../tests/research/test_experiments.py)

Run this file: `uv run --no-sync python runner.py tests run --test test_experiments.py`.

Module dependencies: `import importlib.util`, `from pathlib import Path`, `from tempfile import TemporaryDirectory`, `import unittest`, `from tests.fixtures import ExperimentFixture`.

**ExperimentTests** — base: `ExperimentFixture`; class guard/patch: `unittest.skipUnless(READY, 'Install requirements-modeling.txt')`.
Class fixture: Inherited setup; see base fixture.

- [`ExperimentTests::test_classification_and_roundtrip`](../../tests/research/test_experiments.py#L21) — Classification and roundtrip.
  - Inputs/setup: `(fitted, oof, summary) = self.fit()`, `key = lab.register('fixture', fitted, oof, summary, root=self.root)`.
  - Expected behavior: `self.assertEqual(len(oof), 8)`, `self.assertEqual(summary['pooled']['brier'], 0.25)`, `self.assertEqual(summary['training_seasons'], list(lab.SEASONS[-3:]))`, `np.testing.assert_allclose(lab.infer(key, sample, self.root), 0.5)`, `self.assertRaises(ValueError) when lab.infer(key, sample.iloc[:, ::-1], self.root)`; 1 further assertion(s) in source.
- [`ExperimentTests::test_regression_registry_rebuild`](../../tests/research/test_experiments.py#L36) — Regression registry rebuild.
  - Inputs/setup: `run = lab.fit_experiment(DummyRegressor(), 'margin', ['home_rest_days'], root=self.root)`, `key = lab.register('baseline', *run, root=self.root)`, `second = lab.register('tuned', *run, root=self.root, parent=key)`.
  - Expected behavior: `self.assertEqual(run[2]['pooled']['mae'], 1)`, `self.assertEqual(len(rows), 2)`, `self.assertEqual(next((r for r in rows if r['run_id'] == second))['parent'], key)`, `self.assertEqual(len(lab.read(self.root / lab.REGISTRY)['models']), 2)`.
- [`ExperimentTests::test_windows`](../../tests/research/test_experiments.py#L47) — Windows.
  - Inputs/setup: `(x, y, _) = lab.development(self.root)`.
  - Expected behavior: `self.assertEqual(x.shape, (38, 130))`, `self.assertNotIn('neutral_site', x)`, `self.assertRaises(ValueError) when list(lab.splits(y, 0))`, `self.assertLess(y.loc[t].game_date.max(), y.loc[v].game_date.min())`, `self.assertEqual(len(t), 2 * w)`.
- [`ExperimentTests::test_holdout_and_blocked_features`](../../tests/research/test_experiments.py#L59) — Holdout and blocked features.
  - Inputs/setup: `self.y.iloc[-1, 0] = '2025-26'`.
  - Expected behavior: `self.assertRaises(ValueError) when list(lab.splits(self.y))`, `self.assertRaises(ValueError) when lab.fit_experiment(DummyClassifier(), 'home_win', [col], root=self.root)`.
- [`ExperimentTests::test_stale_snapshot`](../../tests/research/test_experiments.py#L67) — Stale snapshot.
  - Inputs/setup: `report = lab.read(self.audit)`.
  - Expected behavior: `self.assertRaises(ValueError) when self.fit()`, `self.assertRaisesRegex(ValueError, 'Changed labels') when self.fit()`.
- [`ExperimentTests::test_metrics`](../../tests/research/test_experiments.py#L77) — Metrics.
  - Inputs/setup: Class/module fixture or direct call.
  - Expected behavior: `self.assertEqual(lab.metrics('total', [100, 105], [102, 103])['rmse'], 2)`, `self.assertIsNone(lab.metrics('home_win', [1], [0.4])['roc_auc'])`, `self.assertRaises(ValueError) when lab.metrics('home_win', [1], [p])`.
- [`ExperimentTests::test_validation_outcome_is_not_fit_input`](../../tests/research/test_experiments.py#L84) — Validation outcome is not fit input.
  - Inputs/setup: `self.y.loc[self.y.season == '2024-25', 'home_win'] = 1`, `patch.object(lab, 'development', return_value=(self.x, self.y, 'test'))`, `(fitted, oof, _) = self.fit()`.
  - Expected behavior: `np.testing.assert_allclose(oof.prediction, 0.5)`, `self.assertGreater(fitted.predict_proba(self.x.iloc[:1, :2])[0, 1], 0.5)`.

## Phase 4A — Advanced feature and study safeguards

### [test_advanced_features.py](../../tests/features/test_advanced_features.py)

- [`AdvancedFeaturesTests::test_full_windows_rates_and_player_summary`](../../tests/features/test_advanced_features.py#L33) — Full windows rates and player summary. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedFeaturesTests::test_target_and_future_outcomes_participation_cannot_leak`](../../tests/features/test_advanced_features.py#L49) — Target and future outcomes participation cannot leak. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedFeaturesTests::test_missing_and_ambiguous_membership_remain_missing`](../../tests/features/test_advanced_features.py#L61) — Missing and ambiguous membership remain missing. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedFeaturesTests::test_strict_keys_and_season_boundary`](../../tests/features/test_advanced_features.py#L70) — Strict keys and season boundary. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedFeaturesTests::test_hub_crosscheck_rejects_changed_rate`](../../tests/features/test_advanced_features.py#L83) — Hub crosscheck rejects changed rate. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedFeaturesTests::test_manifest_tamper_rejected`](../../tests/features/test_advanced_features.py#L100) — Manifest tamper rejected. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.

### [test_advanced_study.py](../../tests/research/test_advanced_study.py)

- [`AdvancedStudyTests::test_tuned_fold_preserves_earlier_config_and_adds_groups`](../../tests/research/test_advanced_study.py#L25) — Tuned fold preserves earlier config and adds groups. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_ablation_variants_do_not_duplicate_or_include_labels`](../../tests/research/test_advanced_study.py#L43) — Ablation variants do not duplicate or include labels. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_paired_oof_checks_exact_labels_and_coverage`](../../tests/research/test_advanced_study.py#L51) — Paired oof checks exact labels and coverage. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_calibration_cannot_learn_current_validation_outcomes`](../../tests/research/test_advanced_study.py#L61) — Calibration cannot learn current validation outcomes. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_intervals_use_only_prior_oof_errors`](../../tests/research/test_advanced_study.py#L76) — Intervals use only prior oof errors. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_no_automatic_promotion_and_negative_result_accepted`](../../tests/research/test_advanced_study.py#L90) — No automatic promotion and negative result accepted. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_synthetic_feature_fit_and_serialization`](../../tests/research/test_advanced_study.py#L97) — Synthetic feature fit and serialization. Synthetic fixtures only; checks the assertions and rejected invalid cases in the linked source.
- [`AdvancedStudyTests::test_review_persists_matched_scores_and_refuses_tamper`](../../tests/research/test_advanced_study.py#L125) — Matched scores and persisted review evidence survive a repeated run; modified predictions are rejected.

## Operational forecasting

Fixed UTC clock, synthetic Phase 3 history, mocked Hub/candidate, temporary private SQLite and source objects. No training or live API requests.

### [test_operational_forecasting.py](../../tests/operational/test_operational_forecasting.py)

- [`ContractTests::test_hub_availability_blocks_without_schedule`](../../tests/operational/test_operational_forecasting.py#L52) — Hub availability blocks without schedule. Offline synthetic or mocked fixtures only.
- [`ContractTests::test_schedule_requires_complete_fresh_utc_unique_and_valid_optional_actual_start`](../../tests/operational/test_operational_forecasting.py#L62) — Schedule requires complete fresh utc unique and valid optional actual start. Offline synthetic or mocked fixtures only.
- [`ContractTests::test_upcoming_today_only_safe_lead_and_no_neutral_or_postponed`](../../tests/operational/test_operational_forecasting.py#L84) — Upcoming today only safe lead and no neutral or postponed. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_prediction_is_immutable_and_repeated_quote_is_idempotent`](../../tests/operational/test_operational_forecasting.py#L122) — Prediction is immutable and repeated quote is idempotent. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_write_rechecks_actual_clock_and_rolls_back_expired_slate`](../../tests/operational/test_operational_forecasting.py#L134) — Write rechecks actual clock and rolls back expired slate. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_reconciliation_revisions_metrics_and_no_duplicates`](../../tests/operational/test_operational_forecasting.py#L145) — Reconciliation revisions metrics and no duplicates. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_postponement_reschedule_and_actual_early_start_excluded`](../../tests/operational/test_operational_forecasting.py#L164) — Postponement reschedule and actual early start excluded. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_schedule_only_scores_separately_and_later_actual_evidence_reclassifies`](../../tests/operational/test_operational_forecasting.py#L174) — Schedule only scores separately and later actual evidence reclassifies. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_late_quote_excluded_even_if_actual_start_is_missing_or_delayed`](../../tests/operational/test_operational_forecasting.py#L199) — Late quote excluded even if actual start is missing or delayed. Offline synthetic or mocked fixtures only.
- [`LedgerTests::test_no_retrospective_rows_enter_performance`](../../tests/operational/test_operational_forecasting.py#L210) — No retrospective rows enter performance. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_future_design_matches_independently_audited_held_back_day`](../../tests/operational/test_operational_forecasting.py#L241) — Future design matches independently audited held back day. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_current_day_changes_cannot_enter_predictors`](../../tests/operational/test_operational_forecasting.py#L250) — Current day changes cannot enter predictors. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_missing_schedule_history_and_mismatched_score_block`](../../tests/operational/test_operational_forecasting.py#L261) — Missing schedule history and mismatched score block. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_mocked_operational_cycle_writes_once_and_no_model_mutation`](../../tests/operational/test_operational_forecasting.py#L272) — Mocked operational cycle writes once and no model mutation. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_advance_previews_use_same_observed_state_without_ledger_predictions`](../../tests/operational/test_operational_forecasting.py#L297) ? Advance previews use the same observed state without recording ledger predictions. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_missing_schedule_blocks_before_candidate_and_records_status`](../../tests/operational/test_operational_forecasting.py#L320) — Missing schedule blocks before candidate and records status. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_inconsistent_today_exports_do_not_change_prior_history`](../../tests/operational/test_operational_forecasting.py#L332) — Inconsistent today exports do not change prior history. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_changed_tipoff_during_inference_does_not_get_old_quote`](../../tests/operational/test_operational_forecasting.py#L340) — Changed tipoff during inference does not get old quote. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_private_source_archive_detects_mutation`](../../tests/operational/test_operational_forecasting.py#L357) — Private source archive detects mutation. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_schedule_reader_uses_explicit_hub_export_and_checks_schema`](../../tests/operational/test_operational_forecasting.py#L367) — Schedule reader uses explicit hub export and checks schema. Offline synthetic or mocked fixtures only.
- [`FeatureCycleTests::test_verify_receipt_and_source_object_tamper`](../../tests/operational/test_operational_forecasting.py#L383) — Verify receipt and source object tamper. Offline synthetic or mocked fixtures only.
## Phase 5J offline season replay

- [`SeasonReplayTests::test_full_coverage_and_cache_reuses_all_slates`](../../tests/operational/test_season_replay.py#L40) — full coverage and cache reuses all slates.
- [`SeasonReplayTests::test_same_day_label_correction_cannot_change_slate_cache`](../../tests/operational/test_season_replay.py#L55) — same day label correction cannot change slate cache.
- [`SeasonReplayTests::test_corrupt_cache_is_refused`](../../tests/operational/test_season_replay.py#L70) — corrupt cache is refused.
- [`SeasonReplayTests::test_archived_snapshot_replay_does_not_write_ledger`](../../tests/operational/test_season_replay.py#L76) — archived snapshot replay does not write ledger.

### Phase 6A daily automation

- [`DailyTests::test_complete_year_boundary`](../../tests/operational/test_daily.py#L42) — complete year boundary.
- [`DailyTests::test_stale_history_stops_before_cycle`](../../tests/operational/test_daily.py#L49) — stale history stops before cycle.
- [`DailyTests::test_denial_stops_without_retry`](../../tests/operational/test_daily.py#L54) — denial stops without retry.
- [`DailyTests::test_blocked_cycle_is_failure`](../../tests/operational/test_daily.py#L59) — blocked cycle is failure.
- [`DailyTests::test_overlap_refused`](../../tests/operational/test_daily.py#L64) — overlap refused.
- [`DailyTests::test_plan_and_opt_in`](../../tests/operational/test_daily.py#L69) — plan and opt in.

### Phase 6B replay and publishing

- [`DailyTests::test_current_publishes_two_documents`](../../tests/operational/test_daily.py#L118) — current publishes two documents.
- [`DailyTests::test_full_includes_history`](../../tests/operational/test_daily.py#L124) — full includes history.
- [`DailyTests::test_incomplete_replay_blocks_export`](../../tests/operational/test_daily.py#L127) — incomplete replay blocks export.
- [`DailyTests::test_wrong_replay_blocks_live`](../../tests/operational/test_daily.py#L131) — wrong replay blocks live.
- [`DailyTests::test_failed_live_skips_docker`](../../tests/operational/test_daily.py#L135) — failed live skips docker.
- [`DailyTests::test_partial_import_is_failure`](../../tests/operational/test_daily.py#L142) — partial import is failure.
- [`DailyTests::test_docker_receipt_parser`](../../tests/operational/test_daily.py#L145) — docker receipt parser.

### Phase 6C GUI startup

- [`DailyTests::test_gui_starts_after_publisher`](../../tests/operational/test_daily.py#L153) — gui starts after publisher.
- [`DailyTests::test_gui_failure_preserves_completed_import`](../../tests/operational/test_daily.py#L160) — gui failure preserves completed import.
- [`DailyTests::test_import_failure_skips_gui`](../../tests/operational/test_daily.py#L167) — import failure skips gui.
- [`DailyTests::test_gui_requires_publish`](../../tests/operational/test_daily.py#L172) — gui requires publish.
- [`DailyTests::test_compose_wait_receipt`](../../tests/operational/test_daily.py#L180) — compose wait receipt.
- [`DailyTests::test_hub_child_uses_process_scoped_remote_signed`](../../tests/operational/test_daily.py#L190) — scope the Hub PowerShell execution policy to its child process.

### Phase 6D monitoring and failure recovery

- [`MonitorTests::test_history_retains_success_on_failure`](../../tests/operational/test_daily_monitor.py#L36) — history retains success on failure.
- [`MonitorTests::test_healthy_scheduled_and_current_publication`](../../tests/operational/test_daily_monitor.py#L47) — healthy scheduled and current publication.
- [`MonitorTests::test_manual_execution_does_not_certify_schedule`](../../tests/operational/test_daily_monitor.py#L50) — manual execution does not certify schedule.
- [`MonitorTests::test_missed_schedule_and_stale_publication`](../../tests/operational/test_daily_monitor.py#L53) — missed schedule and stale publication.
- [`MonitorTests::test_interrupted_vs_running`](../../tests/operational/test_daily_monitor.py#L62) — interrupted vs running.
- [`MonitorTests::test_first_run_and_grace`](../../tests/operational/test_daily_monitor.py#L67) — first run and grace.
- [`MonitorTests::test_read_only_missing_history`](../../tests/operational/test_daily_monitor.py#L71) — read only missing history.
- [`RecoveryTests::test_recovery_no_provider_or_forecast_mutation`](../../tests/operational/test_daily_monitor.py#L118) — recovery no provider or forecast mutation.
- [`RecoveryTests::test_recovery_requires_current_verified_cycle`](../../tests/operational/test_daily_monitor.py#L125) — recovery requires current verified cycle.
- [`RecoveryTests::test_stale_export_never_publishes`](../../tests/operational/test_daily_monitor.py#L130) — stale export never publishes.
- [`PublisherTests::test_invalid_batch_keeps_previous_files`](../../tests/operational/test_daily_monitor.py#L159) — invalid batch keeps previous files.
- [`PublisherTests::test_replace_failure_rolls_back_and_new_files_removed`](../../tests/operational/test_daily_monitor.py#L166) — replace failure rolls back and new files removed.
- [`PublisherTests::test_interrupted_batch_recovers_before_next_import`](../../tests/operational/test_daily_monitor.py#L178) — interrupted batch recovers before next import.
- [`PublisherTests::test_current_import_preserves_other_seasons`](../../tests/operational/test_daily_monitor.py#L193) — current import preserves other seasons.

### Phase 7A read-only model lifecycle review

- [`InventoryTests::test_inventory_readonly_without_deserializing_model`](../../tests/production/test_lifecycle.py#L48) — inventory readonly without deserializing model. Offline synthetic fixtures.
- [`InventoryTests::test_tamper_each_artifact_refused`](../../tests/production/test_lifecycle.py#L56) — tamper each artifact refused. Offline synthetic fixtures.
- [`InventoryTests::test_inconsistent_readiness_and_invalid_identity_refused`](../../tests/production/test_lifecycle.py#L66) — inconsistent readiness and invalid identity refused. Offline synthetic fixtures.
- [`InventoryTests::test_staged_only_does_not_select_candidate`](../../tests/production/test_lifecycle.py#L74) — staged only does not select candidate. Offline synthetic fixtures.
- [`InventoryTests::test_ledger_missing_and_readonly_connection`](../../tests/production/test_lifecycle.py#L81) — ledger missing and readonly connection. Offline synthetic fixtures.
- [`InventoryTests::test_review_separates_timing_and_refuses_conflicting_provenance`](../../tests/production/test_lifecycle.py#L97) — review separates timing and refuses conflicting provenance. Offline synthetic fixtures.

### Phase 7B controlled retraining

Run the production group. Synthetic fixtures only; no production training or live Hub contact.

- [`AuthorizationTests::test_preview_and_explicit_confirmation`](../../tests/production/test_retraining.py#L41) — Preview and explicit confirmation.
- [`AuthorizationTests::test_cli_rejects_missing_and_conflicting_authorization`](../../tests/production/test_retraining.py#L54) — Cli rejects missing and conflicting authorization.
- [`AuthorizationTests::test_atomic_registration_and_repeat_no_fit`](../../tests/production/test_retraining.py#L62) — Atomic registration and repeat no fit.
- [`AuthorizationTests::test_worker_failure_timeout_and_input_change_isolate_publication`](../../tests/production/test_retraining.py#L82) — Worker failure timeout and input change isolate publication.
- [`AuthorizationTests::test_single_writer_and_no_overwrite`](../../tests/production/test_retraining.py#L99) — Single writer and no overwrite.
- [`AuthorizationTests::test_split_whole_dates_and_minimum_sample`](../../tests/production/test_retraining.py#L112) — Split whole dates and minimum sample.
- [`ChronologyTests::test_partition_refuses_alignment_and_future_date`](../../tests/production/test_retraining.py#L123) — Partition refuses alignment and future date.
- [`ChronologyTests::test_actual_small_clone_fit_uses_training_rows_only`](../../tests/production/test_retraining.py#L135) — Actual small clone fit uses training rows only.
- [`ChronologyTests::test_validation_quotes_before_outcomes_and_preserves_state`](../../tests/production/test_retraining.py#L161) — Validation quotes before outcomes and preserves state.

### Phase 7C paired comparison and local activation

Offline synthetic fixtures only; no real training, Hub contact or deployment.

- [`ActivationTests::test_plan_readonly_and_explicit_authorization`](../../tests/production/test_activation.py#L31) — Plan readonly and explicit authorization.
- [`ActivationTests::test_atomic_activation_and_rollback_preserve_history`](../../tests/production/test_activation.py#L45) — Atomic activation and rollback preserve history.
- [`ActivationTests::test_failed_publication_and_busy_lock_leave_active_unchanged`](../../tests/production/test_activation.py#L59) — Failed publication and busy lock leave active unchanged.
- [`ActivationTests::test_history_tamper_never_falls_back`](../../tests/production/test_activation.py#L71) — History tamper never falls back.
- [`ActivationTests::test_operational_selection_verifies_pinned_target`](../../tests/production/test_activation.py#L80) — Operational selection verifies pinned target.
- [`ActivationTests::test_thresholds_cannot_remove_prospective_requirement`](../../tests/production/test_activation.py#L93) — Thresholds cannot remove prospective requirement.
- [`ActivationTests::test_shadow_path_is_separate_and_rejects_traversal`](../../tests/production/test_activation.py#L103) — Shadow path is separate and rejects traversal.
- [`PairedTests::test_paired_metrics_calibration_intervals_and_regression_gate`](../../tests/production/test_activation.py#L111) — Paired metrics calibration intervals and regression gate.
- [`PairedTests::test_prospective_actual_required_and_matches_predictors`](../../tests/production/test_activation.py#L130) — Prospective actual required and matches predictors.
- [`PairedTests::test_candidate_history_prefix_is_not_replayed_twice`](../../tests/production/test_activation.py#L149) — Candidate history prefix is not replayed twice.
- [`PairedTests::test_shadow_cycle_does_not_touch_main_prediction_ledger`](../../tests/production/test_activation.py#L167) — Shadow cycle does not touch main prediction ledger.
- [`PairedTests::test_dashboard_refuses_pre_activation_snapshot_even_after_rollback`](../../tests/production/test_activation.py#L193) — Dashboard refuses stale cycle publication after rollback.
