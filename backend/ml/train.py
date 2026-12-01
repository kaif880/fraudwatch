"""Train the fraud model.

    python -m ml.train --data ../data/creditcard.csv --out ../models/model.joblib
    python -m ml.train --synthetic --out ../models/model.joblib
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_curve, precision_score, recall_score,
                             roc_auc_score)

from app.features import FEATURES
from ml.synthetic import make_synthetic


def time_split(frame: pd.DataFrame):
    """Oldest 60% train, next 20% validation, newest 20% test (no future leakage)."""
    ordered = frame.sort_values("Time", kind="stable").reset_index(drop=True)
    a, b = int(len(ordered) * 0.6), int(len(ordered) * 0.8)
    parts = ordered.iloc[:a], ordered.iloc[a:b], ordered.iloc[b:]
    for name, part in zip(("train", "validation", "test"), parts):
        if part["Class"].nunique() < 2:
            raise ValueError(f"{name} split needs both classes; use more data")
    return parts


def build_model(kind: str):
    if kind in ("auto", "xgboost"):
        try:
            from xgboost import XGBClassifier

            return "xgboost", XGBClassifier(
                n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
                colsample_bytree=0.8, min_child_weight=2, reg_lambda=2.0,
                eval_metric="aucpr", tree_method="hist", random_state=42, n_jobs=-1,
            )
        except ImportError:
            if kind == "xgboost":
                raise
    from sklearn.ensemble import HistGradientBoostingClassifier

    return "sklearn-hgb", HistGradientBoostingClassifier(
        learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=50,
        l2_regularization=2.0, early_stopping=False, random_state=42,
    )


def pick_threshold(y_true, probabilities, beta: float = 2.0) -> float:
    """Threshold with the best F-beta; beta=2 weighs recall above precision."""
    precision, recall, thresholds = precision_recall_curve(y_true, probabilities)
    p, r = precision[:-1], recall[:-1]
    f = (1 + beta**2) * p * r / np.maximum(beta**2 * p + r, 1e-12)
    return float(thresholds[int(np.argmax(f))])


def train(frame: pd.DataFrame, synthetic: bool, kind: str = "auto") -> dict:
    required = set(FEATURES) | {"Time", "Class"}
    if missing := required - set(frame.columns):
        raise ValueError(f"data is missing columns: {sorted(missing)}")
    train_set, validation, test = time_split(frame)
    model_name, model = build_model(kind)
    model.fit(train_set[FEATURES], train_set["Class"])

    threshold = pick_threshold(validation["Class"], model.predict_proba(validation[FEATURES])[:, 1])
    probabilities = model.predict_proba(test[FEATURES])[:, 1]
    predicted = probabilities >= threshold
    tn, fp, fn, tp = confusion_matrix(test["Class"], predicted, labels=[0, 1]).ravel()
    metrics = {
        "pr_auc": round(float(average_precision_score(test["Class"], probabilities)), 4),
        "roc_auc": round(float(roc_auc_score(test["Class"], probabilities)), 4),
        "precision": round(float(precision_score(test["Class"], predicted, zero_division=0)), 4),
        "recall": round(float(recall_score(test["Class"], predicted, zero_division=0)), 4),
        "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "test_rows": int(len(test)),
        "test_frauds": int(test["Class"].sum()),
    }

    normal = train_set.loc[train_set["Class"] == 0, FEATURES]
    median = normal.median()
    scale = (normal.quantile(0.75) - normal.quantile(0.25)) / 1.349
    scale = scale.where(scale > 1e-9, 1.0)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    digest = hashlib.sha256(pd.util.hash_pandas_object(frame, index=False).values.tobytes()).hexdigest()[:8]
    return {
        "model": model,
        "features": list(FEATURES),
        "threshold": threshold,
        "version": f"{model_name}-{'synthetic-' if synthetic else ''}{stamp}-{digest}",
        "synthetic": synthetic,
        "metrics": metrics,
        "normal_median": median.to_dict(),
        "normal_scale": scale.to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--data", type=Path, help="path to Kaggle creditcard.csv")
    source.add_argument("--synthetic", action="store_true", help="made-up data (demo only)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=["auto", "xgboost", "sklearn"], default="auto")
    args = parser.parse_args()

    frame = make_synthetic() if args.synthetic else pd.read_csv(args.data)
    bundle = train(frame, synthetic=args.synthetic, kind=args.model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.out.with_suffix(".tmp")
    joblib.dump(bundle, temporary)
    temporary.replace(args.out)
    report = {k: bundle[k] for k in ("version", "synthetic", "threshold", "metrics")}
    args.out.with_suffix(".metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if args.synthetic:
        print("\nWARNING: synthetic data. These metrics do not describe real fraud detection.")


if __name__ == "__main__":
    main()
