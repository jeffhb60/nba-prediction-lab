import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import test_experiments as fixtures

if fixtures.READY:
    import pandas as pd
    import production_refit as p


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ProductionTests(unittest.TestCase):
    def test_review(self):
        e = dict(status="INVESTIGATE", predictions_sha256="same", failed=["champion_margin.mae"])
        d = dict(selection=p.h.PIN, predictions_sha256="same", production_approved=False,
                 mae=11.289, limit=11.25)
        with patch.object(p, "REVIEWED", (p.h.digest_json(e), p.h.digest_json(d))):
            outcome = p.decision(e, d)
            self.assertFalse(outcome["deployment_approved"])
            self.assertEqual(outcome["margin"], "conditional")
            with self.assertRaises(ValueError):
                p.decision(e, dict(d, limit=12))

    def test_slate(self):
        state = p.cold.History()
        state.ratings.start(p.h.SEASON)
        state.ratings.through = "2026-04-01"
        state.current = {str(i):(82, 8200, 8200) for i in range(4)}
        state.ratings.ratings = dict.fromkeys(state.current, 1500)
        state.count, state.points = 328, 32800
        model = dict(state=state, features=["home_history_games","away_history_games","diff_history_games"])
        _, x, g = p.probe(model)
        with patch.object(p.h, "predict", return_value=pd.DataFrame({"a":[1,2]})):
            p.forecast(model, x, g)
        self.assertEqual(state.ratings.season, p.h.SEASON)
        for bad, games in [(x.assign(total=212),g), (x.assign(home_history_games=1),g),
                           (x,g.assign(game_date="2026-04-01")), (x,g.assign(season=p.h.SEASON)),
                           (x,g.assign(home_team_id="1")), (x,g.iloc[::-1])]:
            with self.assertRaises(ValueError):
                p.forecast(model, bad, games)

    def test_tamper_before_load(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/p.STORE/"test"
            p.lab.write(folder/"manifest.json", {})
            p.lab.write(root/p.INDEX, dict(candidates={"test":dict(manifest_sha256="invalid")}))
            with patch.object(p.joblib,"load") as loader, self.assertRaises(ValueError):
                p.load(root, "test")
            loader.assert_not_called()

    def test_boundary_rules(self):
        for n in (0,9,10,19,20):
            row = dict(history=n)
            row.update({"home_win__Tuned Linear":.6, "home_win__HistGradientBoosting":.4,
                        "margin__Linear":4, "margin__LightGBM":2, "total__Tuned Linear":218,
                        "total__Linear":216, "total__Tuned Random Forest":222})
            for role, win, m, late in (("champion_",.6,4,218),("challenger_",.4+n*.01,2+n*.1,216)):
                total = 222 if n < 10 else late
                row[role+"home_win"] = win
                row[role+"home_score"], row[role+"away_score"] = (total+m)/2, (total-m)/2
                for key, value in ((role+"margin",m),(role+"total",total)):
                    row[key] = value
                    for level, width in (("80",10),("95",15)):
                        row[key+"_lo"+level], row[key+"_hi"+level] = value-width, value+width
            out = pd.DataFrame([row])
            p.verify_outputs(out,n)
            with self.assertRaises(AssertionError):
                p.verify_outputs(out.assign(champion_total=0),n)
