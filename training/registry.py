"""Which model is in use, which one it replaced, and what each needs to run.

MLflow aliases do the work: "champion" is in use, "previous" is what rollback
restores. Each model's drift reference is stored with the model, so switching the
alias switches both.
"""

import os
from typing import NamedTuple

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")

import mlflow
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

TRACKING = "sqlite:///mlflow.db"
EXPERIMENT = "fraud-stream"
MODEL_NAME = "fraud-xgboost"
CHAMPION, PREVIOUS = "champion", "previous"
REFERENCE_FILE = "drift_reference.json"
LABELS_UNTIL = "labels_until"  # newest label time used to build the model


class Loaded(NamedTuple):
    model: object
    number: str
    labels_until: int

    @property
    def version(self) -> str:
        return f"{MODEL_NAME}/{self.number}"


class Registry:
    def __init__(self, tracking: str = TRACKING):
        mlflow.set_tracking_uri(tracking)
        self.client = MlflowClient(tracking)

    def number(self, alias: str) -> str | None:
        try:
            return str(self.client.get_model_version_by_alias(MODEL_NAME, alias).version)
        except MlflowException:
            return None

    def champion(self) -> Loaded:
        number = self.number(CHAMPION)
        if number is None:
            raise SystemExit("no model registered: run python -m training.train_xgboost")
        tags = self.client.get_model_version(MODEL_NAME, number).tags
        model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{number}")
        return Loaded(model, number, int(tags[LABELS_UNTIL]))

    def add(self, model, labels_until: int) -> str:
        """Log and register a model inside the active run. Does not put it in use."""
        info = mlflow.sklearn.log_model(
            model, name="model", registered_model_name=MODEL_NAME, serialization_format="cloudpickle"
        )
        number = str(info.registered_model_version)
        self.client.set_model_version_tag(MODEL_NAME, number, LABELS_UNTIL, str(labels_until))
        return number

    def save_reference(self, number: str, reference: dict) -> None:
        run = self.client.get_model_version(MODEL_NAME, number).run_id
        self.client.log_dict(run, reference, REFERENCE_FILE)

    def reference(self, number: str) -> dict:
        run = self.client.get_model_version(MODEL_NAME, number).run_id
        return mlflow.artifacts.load_dict(f"runs:/{run}/{REFERENCE_FILE}")

    def promote(self, number: str) -> None:
        """Put a model in use and remember the one it replaces."""
        current = self.number(CHAMPION)
        if current == number:
            return
        if current is not None:
            self.reference(number)  # refuse to switch to a model we could not monitor
            self.client.set_registered_model_alias(MODEL_NAME, PREVIOUS, current)
        self.client.set_registered_model_alias(MODEL_NAME, CHAMPION, number)

    def rollback(self) -> tuple[str, str]:
        """Put the previous model back in use. Returns (removed, restored)."""
        current, previous = self.number(CHAMPION), self.number(PREVIOUS)
        if previous is None:
            raise SystemExit("nothing to roll back to: no model has been replaced")
        self.client.set_registered_model_alias(MODEL_NAME, CHAMPION, previous)
        # One step back only: otherwise a second rollback would undo the first.
        self.client.delete_registered_model_alias(MODEL_NAME, PREVIOUS)
        return current, previous
