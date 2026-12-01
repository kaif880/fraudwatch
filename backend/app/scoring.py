"""Load a trained bundle and turn feature rows into risk decisions."""
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .features import FEATURES


@dataclass(frozen=True)
class Score:
    risk_score: float  # 0-100, model output x 100
    is_anomaly: bool
    risk_level: str
    unusual_features: list[dict]


class Scorer:
    def __init__(self, bundle: dict):
        if bundle["features"] != FEATURES:
            raise ValueError("model was trained with a different feature list; retrain it")
        self.model = bundle["model"]
        self.threshold = float(bundle["threshold"])
        self.version = bundle["version"]
        self.synthetic = bool(bundle["synthetic"])
        self.metrics = bundle["metrics"]
        self._median = np.array([bundle["normal_median"][f] for f in FEATURES])
        self._scale = np.array([bundle["normal_scale"][f] for f in FEATURES])

    @classmethod
    def load(cls, path: str | Path) -> "Scorer":
        # joblib uses pickle: only ever load files produced by ml/train.py.
        return cls(joblib.load(path))

    def level(self, p: float) -> str:
        if p >= self.threshold:
            return "critical" if p >= max(0.9, self.threshold) else "high"
        return "medium" if p >= self.threshold / 2 else "low"

    def _unusual(self, values: np.ndarray, top: int = 3) -> list[dict]:
        """Features farthest from typical normal traffic.

        This describes the input. It is NOT a model attribution (not SHAP).
        """
        z = (values - self._median) / self._scale
        order = np.argsort(-np.abs(z))[:top]
        return [
            {"feature": FEATURES[i], "deviation": round(float(z[i]), 2)}
            for i in order
            if abs(z[i]) >= 3
        ]

    def score_many(self, rows: list[dict[str, float]]) -> list[Score]:
        if not rows:
            return []
        frame = pd.DataFrame(rows, columns=FEATURES)
        probabilities = self.model.predict_proba(frame)[:, 1]
        matrix = frame.to_numpy(dtype=float)
        results = []
        for p, values in zip(probabilities, matrix):
            p = float(p)
            results.append(
                Score(
                    risk_score=round(p * 100, 2),
                    is_anomaly=p >= self.threshold,
                    risk_level=self.level(p),
                    unusual_features=self._unusual(values),
                )
            )
        return results
