"""Made-up data with the same columns as the Kaggle file.

For tests and smoke runs only. Metrics from it say nothing about real fraud.
"""
import numpy as np
import pandas as pd


def make_synthetic(n: int = 20_000, fraud_rate: float = 0.02, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    labels = (rng.random(n) < fraud_rate).astype(int)
    values = rng.normal(0, 1, size=(n, 28))
    for column, shift in {1: -2.0, 3: -2.5, 4: 2.0, 10: -2.2, 12: -2.5, 14: -3.0, 17: -2.0}.items():
        noisy_shift = rng.normal(shift, 1.0, size=n)
        values[:, column - 1] += labels * noisy_shift
    frame = pd.DataFrame(values, columns=[f"V{i}" for i in range(1, 29)])
    frame.insert(0, "Time", np.sort(rng.uniform(0, 172_800, size=n)))
    frame["Amount"] = np.round(rng.lognormal(3.2, 1.3, size=n), 2)
    frame["Class"] = labels
    return frame
