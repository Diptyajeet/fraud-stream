"""The Python side of the public demo. Pyodide runs this inside the visitor's browser.

It scores with the project's own feature, scoring and wording code. Only two parts
differ from the server: XGBoost calculates the SHAP values, because the shap library
cannot run in a browser, and a small class replaces the scikit-learn encoder, which
saves the visitor a large download. Tests compare the results with the server's.
"""

import json
import os
import secrets
import sys
from pathlib import Path
from types import ModuleType

import numpy as np

try:
    import scipy.sparse  # noqa: F401
except ImportError:
    # XGBoost imports SciPy to recognise its sparse tables, and for models with several
    # classes. Neither is used here, so empty stand-ins save the visitor 14 MB.
    scipy = ModuleType("scipy")
    scipy.sparse = ModuleType("scipy.sparse")
    scipy.special = ModuleType("scipy.special")
    scipy.special.softmax = None
    for name in ("csr_matrix", "csc_matrix", "coo_matrix", "spmatrix",
                 "csr_array", "csc_array", "coo_array"):
        setattr(scipy.sparse, name, type(name, (), {}))
    sys.modules |= {
        "scipy": scipy, "scipy.sparse": scipy.sparse, "scipy.special": scipy.special
    }

import xgboost

from api import examples, files, scoring
from features.explain import Explainer
from streaming.scorer import Scorer
from training.calibration import Calibrator


class Encoder:
    """One 0-or-1 column per category, then the other columns unchanged."""

    def __init__(self, categories: list[str], numeric: list[str]):
        self.categories, self.numeric = categories, numeric

    def get_feature_names_out(self) -> list[str]:
        return [f"one_hot__category_{c}" for c in self.categories] + [
            f"keep__{n}" for n in self.numeric
        ]

    def transform(self, df) -> np.ndarray:
        category = df["category"].to_numpy()[:, None] == np.array(self.categories, dtype=object)
        return np.hstack([category.astype(float), df[self.numeric].to_numpy(dtype=float)])


class Trees:
    """The trees, used for both scores and SHAP values."""

    def __init__(self, path: Path, rounds: int):
        self.booster = xgboost.Booster(model_file=str(path))
        self.booster.set_param({"nthread": 1})
        self.rounds = (0, rounds)

    def predict(self, x: np.ndarray, **options) -> np.ndarray:
        return self.booster.predict(xgboost.DMatrix(x), iteration_range=self.rounds, **options)

    def shap_values(self, x: np.ndarray) -> np.ndarray:
        return self.predict(x, pred_contribs=True)[:, :-1]  # the last column is the base


class Model:
    """What Scorer and Explainer need from a CalibratedModel."""

    def __init__(self, folder: Path):
        about = json.loads((folder / "about.json").read_text())
        self.version = about["version"]
        self.threshold = about["threshold"]
        self.calibrator = Calibrator(about["slope"], about["intercept"])
        self.trees = Trees(folder / "model.json", about["rounds"])
        self.model = {"encode": Encoder(about["categories"], about["numeric"])}

    def score_rows(self, df) -> np.ndarray:
        return self.calibrator.apply(self.trees.predict(self.model["encode"].transform(df)))


def load(folder: str) -> Scorer:
    # Cards in a visitor's file are hashed with a key that lasts until the page closes.
    os.environ.setdefault("CARD_HASH_KEY", secrets.token_hex(32))
    model = Model(Path(folder))
    return Scorer(model, model.version, scoring.Forget(), Explainer(model, model.trees))


def answer(scorer: Scorer, name: str, options: dict, body: bytes) -> tuple[int, bytes]:
    """The same answers as the server, as a status code and content."""
    try:
        if name == "try":
            result = scoring.try_one(scorer, json.loads(body))
        elif name == "check":
            result = scoring.score_file(scorer, body, options["format"])
            if options.get("save_as"):
                return 200, scoring.results_file(result["rows"], options["save_as"])
        elif name == "sample":
            rows = examples.sample_rows()
            return 200, files.write_rows(rows, list(rows[0]), options["format"])
        elif name == "table":
            table = json.loads(body)
            return 200, files.write_rows(table["rows"], table["columns"], options["format"])
        else:
            raise files.BadFile("Unknown request.")
    except files.BadFile as error:
        return 422, json.dumps({"detail": str(error)}).encode()
    return 200, json.dumps(result, default=lambda time: time.isoformat()).encode()
