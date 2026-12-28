"""Resolve legacy code receipts without changing historical evidence.

A migration pair only authorizes the exact original and exact reviewed migrated
source bytes (including checkout LF/CRLF variants). Other changes fail closed.
"""
from hashlib import sha256
from pathlib import Path

MODULES = {'check_hub': 'data', 'hub_config': 'data', 'research_data': 'data', 'research_dataset': 'data', 'season_refresh': 'data', 'research_features': 'features', 'research_integrity': 'features', 'home_benchmark': 'models', 'elo_baseline': 'models', 'logistic_baseline': 'models', 'logistic_elo': 'models', 'ridge_baseline': 'models', 'forest_baseline': 'models', 'extra_trees_baseline': 'models', 'hist_baseline': 'models', 'boost_suite': 'models', 'experiments': 'research', 'training_windows': 'research', 'cold_start': 'research', 'tuning_core': 'research', 'tuning_studies': 'research', 'ensemble_lab': 'research', 'selection_lab': 'research', 'score_lab': 'research', 'score_sim': 'research', 'score_review': 'research', 'final_evaluation': 'evaluation', 'holdout_replay': 'evaluation', 'holdout_report': 'evaluation', 'margin_review': 'evaluation', 'production_refit': 'production', 'current_season': 'monitoring'}

# Populated from the audited pre-migration Git tree and final changed source.
MIGRATIONS = {
    "production_refit.py": {
        "before": [
            "5a5b0c582cd0b62a8b126c1fb62ad03906a2e7ea35c4f5d36185e54cb58887f1",
            "5e92b6c05c2b3e6cc202f7b47e50234efe626ca04399084674f26b81a49a70ff"
        ],
        "after": [
            "8def04a31b4177d23cf91243197c1ed50f58ac03bd24dd6f969fcd7f56ea8cdd",
            "b8449baa5e2ee5da7c273814a0f3df2f3b2e06b7c0eabe64c5fdaa7a6dc373f3"
        ]
    },
    "holdout_replay.py": {
        "before": [
            "a69be785ff67db98e024f07c0a0d296de079762d73bb36f298a086a520a68775",
            "f7e2c8c388b43b4c7fd05a4eb2dc7dffbab63eac1295e3f349fff4d05c922fa8"
        ],
        "after": [
            "a69be785ff67db98e024f07c0a0d296de079762d73bb36f298a086a520a68775",
            "f7e2c8c388b43b4c7fd05a4eb2dc7dffbab63eac1295e3f349fff4d05c922fa8"
        ]
    },
    "cold_start.py": {
        "before": [
            "1bf070b26529f296fb33524f8fe51bdb06aff0ac8bcb84297894ec6370b13294",
            "2812c9219393598d77f657204a841c4851b9af16bbd044f0ac36aefab28ae161"
        ],
        "after": [
            "1bf070b26529f296fb33524f8fe51bdb06aff0ac8bcb84297894ec6370b13294",
            "2812c9219393598d77f657204a841c4851b9af16bbd044f0ac36aefab28ae161"
        ]
    },
    "tuning_core.py": {
        "before": [
            "202aa733aa9a7d32fc3876127a923eb3f9967f289e0820073a1d154fb800be37",
            "54280e1d9a0d6dad6d22d73514477026a920fe7116b6b27cfa0612383bfe984b"
        ],
        "after": [
            "202aa733aa9a7d32fc3876127a923eb3f9967f289e0820073a1d154fb800be37",
            "54280e1d9a0d6dad6d22d73514477026a920fe7116b6b27cfa0612383bfe984b"
        ]
    },
    "selection_lab.py": {
        "before": [
            "6cd661e7ac698684c5e000a27724b2d2edab03ecc2d554f3a2bb41d3eb427ed1",
            "886432655a458b70e4cb9e3b430829a70a68b641d878b650ca573cdaf3e3cd1d"
        ],
        "after": [
            "6cd661e7ac698684c5e000a27724b2d2edab03ecc2d554f3a2bb41d3eb427ed1",
            "886432655a458b70e4cb9e3b430829a70a68b641d878b650ca573cdaf3e3cd1d"
        ]
    },
    "boost_suite.py": {
        "before": [
            "48d3ec28aca7a1b0a58c76b02b1805446901d523ddd382207e2163e6ae6464cd",
            "7b4b8df746dc579da228f196d7d9112f5f158a2a4ef2b058b87c07ee3accec3e"
        ],
        "after": [
            "48d3ec28aca7a1b0a58c76b02b1805446901d523ddd382207e2163e6ae6464cd",
            "7b4b8df746dc579da228f196d7d9112f5f158a2a4ef2b058b87c07ee3accec3e"
        ]
    },
    "experiments.py": {
        "before": [
            "4826d66d03652332c058db0c6bda8a69de39e3cd985d0dd75e00ab61f751c285",
            "7478010ee3ea78e16dfa09f0042057becdeef6e07bf8a25cf2957fdffd80fd39"
        ],
        "after": [
            "4826d66d03652332c058db0c6bda8a69de39e3cd985d0dd75e00ab61f751c285",
            "7478010ee3ea78e16dfa09f0042057becdeef6e07bf8a25cf2957fdffd80fd39"
        ]
    },
    "elo_baseline.py": {
        "before": [
            "06deb176d816eb5a7d85785e94c29c7947eb26d9c95ddbd28b0a20096ccfef5b",
            "d60ae7f904dcf82ea62b306d33dc0cde9d6522a9d4bc0a92c6e0e20266efc720"
        ],
        "after": [
            "06deb176d816eb5a7d85785e94c29c7947eb26d9c95ddbd28b0a20096ccfef5b",
            "d60ae7f904dcf82ea62b306d33dc0cde9d6522a9d4bc0a92c6e0e20266efc720"
        ]
    },
    "logistic_elo.py": {
        "before": [
            "4555c8a37e33784c66338eabb8a223d698540b1f0678004d47cf09a92a6592d2",
            "d77fa59f4872d846ff3caacb87607a197f65227a6c4fe2d993cfe69dfc55ae65"
        ],
        "after": [
            "4555c8a37e33784c66338eabb8a223d698540b1f0678004d47cf09a92a6592d2",
            "d77fa59f4872d846ff3caacb87607a197f65227a6c4fe2d993cfe69dfc55ae65"
        ]
    },
    "current_season.py": {
        "before": [
            "275de7991e3548ec3787e22fafac5cf06d93e61c52168c94f47cb230b9c4e65c",
            "301306085a47ad3ba31462135f2f04c687523b4aa5944f606f48ee5afbe69046"
        ],
        "after": [
            "0fe1eae4a9991d10e8ee3ecf52bcced76a17d8ff75f12a7cf5c283bbe4367b3f",
            "6be2bb22687e87ebfa1e2f373804194f1758a713fb77f30dfea175b07f5f2438"
        ]
    },
    "research_data.py": {
        "before": [
            "7ad2547398c9ac0836565b0479c1fbbaecc1fc5136d783d829b11a4d13d9caf4",
            "835c862f039d56cfcdf1ae2dfb18cfaf9686f0e2d71fc23fc7e5fbef5b7d371b"
        ],
        "after": [
            "7ad2547398c9ac0836565b0479c1fbbaecc1fc5136d783d829b11a4d13d9caf4",
            "835c862f039d56cfcdf1ae2dfb18cfaf9686f0e2d71fc23fc7e5fbef5b7d371b"
        ]
    },
    "research_features.py": {
        "before": [
            "24f5cfcd2b32c17f7070567d0d8a87ce7881648e9157cfa8aba6ef16b199c32c",
            "41f1ef6310ff288532b36a0d0c5777d9dea4bf8d77caa3665aebc17496e78317"
        ],
        "after": [
            "24f5cfcd2b32c17f7070567d0d8a87ce7881648e9157cfa8aba6ef16b199c32c",
            "41f1ef6310ff288532b36a0d0c5777d9dea4bf8d77caa3665aebc17496e78317"
        ]
    },
    "research_integrity.py": {
        "before": [
            "20f1957dc1d8af48a361a8ee6fc627b4ef429b689629d070301223b97ce95006",
            "bb06679fbef209fbc1ebeffc3ea325d4b3d9bb9a984f9aff3abd24328001c7d2"
        ],
        "after": [
            "20f1957dc1d8af48a361a8ee6fc627b4ef429b689629d070301223b97ce95006",
            "bb06679fbef209fbc1ebeffc3ea325d4b3d9bb9a984f9aff3abd24328001c7d2"
        ]
    },
    "holdout_report.py": {
        "before": [
            "25242adb1b0a6764b26a9ae9b58dd3ac06c7f85357aa3609c8ddbf581e99af56",
            "71b58074207a4e8156c1451cf7c1e9091772b59fb058be81894b93a5b470db4b"
        ],
        "after": [
            "25242adb1b0a6764b26a9ae9b58dd3ac06c7f85357aa3609c8ddbf581e99af56",
            "71b58074207a4e8156c1451cf7c1e9091772b59fb058be81894b93a5b470db4b"
        ]
    }
}


def source_path(root, name):
    if name not in {key + ".py" for key in MODULES}:
        raise ValueError(f"Unknown legacy source: {name}")
    root = Path(root)
    path = root / "src" / "nba_prediction_lab" / MODULES[name[:-3]] / name
    if path.is_file():
        return path
    # Explicit support for old-layout checkouts and isolated synthetic fixtures.
    legacy = root / name
    if legacy.is_file():
        return legacy
    raise FileNotFoundError(path)


def source_digest(root, name):
    return sha256(source_path(root, name).read_bytes()).hexdigest()


def code_matches(root, code):
    if not isinstance(code, dict) or not code:
        return False
    for name, expected in code.items():
        actual = source_digest(root, name)
        if actual == expected:
            continue
        pair = MIGRATIONS.get(name)
        if not pair or actual not in pair["after"] or expected not in pair["before"]:
            return False
    return True


def same_context(root, original, current):
    """Compare every non-code field exactly and check the original source receipt."""
    return (original.keys() == current.keys()
            and {k: v for k, v in original.items() if k != "code"}
            == {k: v for k, v in current.items() if k != "code"}
            and original["code"].keys() == current["code"].keys()
            and code_matches(root, original["code"]))
