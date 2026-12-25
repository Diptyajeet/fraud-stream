"""Why the model gave a score, using SHAP values.

Effects are in log-odds: positive raises the fraud score and negative lowers it.
They describe what the model reacted to, not what caused a fraud.
"""

import numpy as np
import pandas as pd

TOP = 3


class Explainer:
    """Explains a CalibratedModel whose last step is a tree model.

    `trees` calculates the SHAP values. The public demo passes its own, because the
    shap library cannot run in a browser.
    """

    def __init__(self, model, trees=None):
        if trees is None:
            import shap

            trees = shap.TreeExplainer(model.model["model"])
        self.encoder = model.model["encode"]
        self.calibrator = model.calibrator
        self.trees = trees
        # "keep__hour" -> "hour", and every "one_hot__category_..." -> "category".
        self.sources = [
            "category" if name.startswith("one_hot__category_") else name.removeprefix("keep__")
            for name in self.encoder.get_feature_names_out()
        ]

    @property
    def base(self) -> float:
        """Log-odds before any feature is considered."""
        start = float(np.ravel(self.trees.expected_value)[0])
        return self.calibrator.slope * start + self.calibrator.intercept

    def effects(self, features: pd.DataFrame) -> pd.DataFrame:
        """One column per original feature. Each row plus `base` gives its log-odds."""
        values = self.trees.shap_values(self.encoder.transform(features))
        by_column = pd.DataFrame(values.T * self.calibrator.slope, index=self.sources)
        # SHAP effects add up, so the category columns can be summed into one.
        combined = by_column.groupby(level=0).sum().T
        return combined.set_index(features.index)

    def top_reasons(self, features: pd.DataFrame) -> list[list[dict]]:
        """For each row, up to three features that raised the score the most."""
        reasons = []
        for _, row in self.effects(features).iterrows():
            largest = row[row > 0].nlargest(TOP)
            reasons.append([{"feature": f, "effect": round(float(e), 4)} for f, e in largest.items()])
        return reasons
