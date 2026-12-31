"""Offline synthetic fold configurations, matching and second-stage safeguards."""
from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import patch

READY = all(find_spec(n) for n in ("pandas","numpy","sklearn","joblib","pyarrow"))
if READY:
    import numpy as np
    import pandas as pd
    from nba_prediction_lab.research import advanced_study as study, advanced_review as review
    from nba_prediction_lab.models import logistic_baseline as logistic


def validation():
    idx = pd.Index([f"g{i}" for i in range(32)],name="game_id")
    y = pd.DataFrame(dict(season=np.repeat(study.FOLDS,8),home_win=[0,1]*16,
                          margin=[-5,7]*16,total=[200,215]*16),index=idx)
    y["game_date"]=pd.to_datetime(y.season.str[:4]+"-12-01")
    return y


@unittest.skipUnless(READY, "Install modeling dependencies")
class AdvancedStudyTests(unittest.TestCase):
    def test_tuned_fold_preserves_earlier_config_and_adds_groups(self):
        cfg = dict(window=7,profile="compact",half_life=3,strength=.1)
        final = dict(window=None,profile="full",half_life=0,strength=10.)
        ref = dict(row=dict(tuning_recipe=final, selections={study.FOLDS[0]:dict(config=cfg,inner=["2019-20","2020-21"]),
                    "refit":dict(config=final,inner=list(study.FOLDS[1:]))},family="Linear"),
                   model=SimpleNamespace(target="home_win",pipeline=logistic.pipeline()))
        columns = ["elo_gap","diff_last10_margin","unused"]+study.extras("full")
        matrix = pd.DataFrame(0.,index=["game"],columns=columns)
        estimator,window,half,selected,chosen = study.fold_pipeline(ref,matrix,"full",study.FOLDS[0])
        self.assertEqual((window,half,chosen),(7,3,cfg))
        self.assertEqual(estimator.named_steps["classifier"].C,.1)
        self.assertNotIn("unused",selected)
        self.assertTrue(set(study.extras("full")) <= set(selected))
        self.assertEqual(estimator.named_steps["select"].columns, selected)
        ref["row"]["selections"][study.FOLDS[0]]["inner"] = [study.FOLDS[0]]
        with self.assertRaises(ValueError):
            study.fold_pipeline(ref,matrix,"full",study.FOLDS[0])

    def test_ablation_variants_do_not_duplicate_or_include_labels(self):
        for variant in study.VARIANTS:
            cols=study.extras(variant)
            self.assertEqual(len(cols),len(set(cols)))
            self.assertNotIn("home_win",cols)
        self.assertEqual(study.extras("full"),study.extras("full-recent"))
        self.assertTrue(set(study.extras("without-player")) < set(study.extras("full")))

    def test_paired_oof_checks_exact_labels_and_coverage(self):
        y=validation()
        frame=pd.DataFrame(dict(season=y.season,actual=y.home_win,prediction=.5),index=y.index)
        pd.testing.assert_frame_equal(frame,study.aligned(frame.iloc[::-1],y,"home_win"))
        with self.assertRaises(ValueError):
            study.aligned(frame.iloc[1:],y,"home_win")
        frame.iloc[0,1]=1
        with self.assertRaises(AssertionError):
            study.aligned(frame,y,"home_win")

    def test_calibration_cannot_learn_current_validation_outcomes(self):
        y=validation()
        a=pd.Series(np.tile([.25,.75],16),index=y.index)
        b=pd.Series(np.tile([.6,.4],16),index=y.index)
        predictions,rules,final,cal=review.chronological("home_win",y,a,b)
        changed=y.copy()
        last=changed.season.eq(study.FOLDS[-1])
        changed.loc[last,"home_win"]=1-changed.loc[last,"home_win"]
        other,new_rules,_,_=review.chronological("home_win",changed,a,b)
        pd.testing.assert_series_equal(predictions.prediction,other.prediction)
        self.assertEqual(rules,new_rules)
        self.assertEqual(set(predictions.season),set(study.FOLDS[1:]))
        self.assertEqual(final["challenger_weight"],0.)
        self.assertTrue(predictions.prediction.between(0,1).all())

    def test_intervals_use_only_prior_oof_errors(self):
        y=validation()
        a=pd.Series(0.,index=y.index)
        b=pd.Series(1.,index=y.index)
        predictions,rules,_,_=review.chronological("margin",y,a,b)
        changed=y.copy()
        changed.loc[changed.season.eq(study.FOLDS[-1]),"margin"] += 100
        other,new_rules,_,_=review.chronological("margin",changed,a,b)
        pd.testing.assert_frame_equal(predictions[["prediction","lo80","hi80","lo95","hi95"]],
                                      other[["prediction","lo80","hi80","lo95","hi95"]])
        self.assertEqual(rules,new_rules)
        self.assertTrue((predictions.lo95<=predictions.lo80).all())
        self.assertTrue((predictions.hi95>=predictions.hi80).all())

    def test_no_automatic_promotion_and_negative_result_accepted(self):
        results=[dict(target=t,variant="full",method="adaptive-blend",gain=.01,ci=[-.1,.2],seasons={"a":.1,"b":.1})
                 for t in review.PRIMARY]
        self.assertTrue(all(v["status"]=="RETAIN_PHASE3_REFERENCE" for v in review.recommendations(results).values()))
        results[0]["ci"]=[.001,.1]
        self.assertEqual(review.recommendations(results)["home_win"]["status"],"REVIEW_CHALLENGER")

    def test_synthetic_feature_fit_and_serialization(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import joblib
        from nba_prediction_lab.research import cold_start as cold, experiments as lab
        from nba_prediction_lab.features import advanced_features as af
        idx=pd.Index([f"x{i}" for i in range(len(lab.SEASONS)*4)],name="game_id")
        y=pd.DataFrame(dict(season=np.repeat(lab.SEASONS,4),home_win=[0,1,0,1]*len(lab.SEASONS)),index=idx)
        y["game_date"]=pd.to_datetime(y.season.str[:4]+"-12-01")
        base=pd.DataFrame(1.,index=idx,columns=logistic.FEATURES)
        extra=pd.DataFrame(1.,index=idx,columns=["elo_gap","early5","early10","early20","strength_gap"])
        advanced=pd.DataFrame(np.tile(np.array([0.,1.,0.,1.]),len(lab.SEASONS))[:,None],
                              index=idx,columns=["fixture"]).reindex(columns=af.COLUMNS,fill_value=0.)
        model=SimpleNamespace(target="home_win",variant="prior",pipeline=logistic.pipeline())
        folds={s:dict(train=len(t),validation=len(v)) for s,t,v in lab.splits(y)}
        ix=y.index[y.season.isin(study.FOLDS)]
        ref=dict(row=dict(target="home_win",window=None,folds=folds,run_id="fixture"),
                 model=model,oof=pd.DataFrame(dict(season=y.loc[ix,"season"],actual=y.loc[ix,"home_win"],prediction=.5)))
        data=dict(refs={"home_win__Linear":ref},x=base,y=y,bundle={"extra":extra},advanced=advanced,context={"fixture":True})
        fitted,oof,meta=study.fit(data,"home_win__Linear","full")
        self.assertEqual(len(oof),16)
        self.assertEqual(meta["folds"]["refit"]["train"],len(y))
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"candidate.joblib"
            joblib.dump(fitted,path)
            sample=study.design(data,ref,"full").tail(4)
            np.testing.assert_allclose(fitted.predict_proba(sample),joblib.load(path).predict_proba(sample),atol=1e-10)

    def test_review_persists_matched_scores_and_refuses_tamper(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from nba_prediction_lab.research import selection_lab as sel, experiments as lab
        y=validation()
        b=dict(rows={},models={},folders={})
        frames={}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for t in review.PRIMARY:
                values=pd.Series(.6 if t=="home_win" else 3.,index=y.index)
                alternative=pd.Series(.4 if t=="home_win" else 4.,index=y.index)
                frames[t+"__A"],frames[t+"__B"]=values,alternative
                for role,name in (("champion","A"),("challenger","B")):
                    key=role+"_"+t
                    col=t+"__"+name
                    b["rows"][key]={"inputs":[col]}
                    b["models"][key]=sel.Forecast("logistic" if t=="home_win" else "ridge")
                    folder=root/key
                    folder.mkdir()
                    b["folders"][key]=folder
                    keep=y.season.isin(study.FOLDS[2:] if t=="home_win" else study.FOLDS[1:])
                    frame=pd.DataFrame(dict(season=y.loc[keep,"season"],actual=y.loc[keep,t],
                                            prediction=frames[col].loc[keep]))
                    frame.to_parquet(folder/"validation.parquet")
            data=dict(bundle=b,y=y,x=pd.DataFrame(dict(home_history_games=range(len(y)),
                                                        away_history_games=range(len(y))),index=y.index),
                      context={"fixture":True},refs={})
            lab.write(root/study.REPORT,{"fixture":True})
            with patch.object(study,"prepare",return_value=data), patch.object(study,"load_predictions",
                    return_value=({"control":frames},{"components":{}})):
                report=review.run(root)
                self.assertFalse(report["deployment_approved"])
                self.assertEqual(len(report["results"]),10)
                self.assertEqual(review.run(root),report)
                self.assertEqual(review.verify(root),report)
                path=root/review.REPORT/"predictions.parquet"
                path.write_bytes(path.read_bytes()+b"tampered")
                with self.assertRaises(ValueError):
                    review.run(root)
