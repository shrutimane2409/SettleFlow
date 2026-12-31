"""Repeatable offline fraud-risk experiment on synthetic events, not a production model."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, precision_recall_fscore_support, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42
FEATURES = ["amount_eur", "recent_payment_count", "minutes_since_last_payment", "new_device"]

def generate(n=12000, seed=SEED):
    """Independent, invented labels sampled from a nonlinear probability; no real records."""
    rng = np.random.default_rng(seed)
    amount = np.minimum(rng.lognormal(4.5, 1.15, n), 10000)
    count = rng.poisson(1.7, n)
    minutes = rng.exponential(45, n)
    device = rng.binomial(1, .14, n)
    # Rare outcomes with noise, interaction and time drift; not SettleFlow's rule labels.
    logit = -4.4 + .7 * np.log1p(amount / 100) + .36 * count + .8 * device
    logit += 1.3 * ((count >= 4) & (minutes < 3)) + .7 * ((amount > 500) & (device == 1))
    logit += np.linspace(0, .35, n)
    probability = 1 / (1 + np.exp(-logit))
    x = np.column_stack([amount, count, minutes, device])
    return x, rng.binomial(1, probability)

def choose_threshold(y, scores):
    """Select on validation only by F1; never tune on held-out test."""
    values = np.linspace(.05, .95, 91)
    def f1(t):
        return precision_recall_fscore_support(y, scores >= t, average="binary", zero_division=0)[2]
    return float(max(values, key=f1))

def evaluate(y, scores, threshold):
    prediction = scores >= threshold
    p, r, f, _ = precision_recall_fscore_support(y, prediction, average="binary", zero_division=0)
    return {
        "average_precision": float(average_precision_score(y, scores)),
        "roc_auc": float(roc_auc_score(y, scores)),
        "precision": float(p), "recall": float(r), "f1": float(f),
        "threshold": threshold, "confusion_matrix": confusion_matrix(y, prediction, labels=[0,1]).tolist(),
    }

def run(n, seed):
    if n < 1000:
        raise ValueError("At least 1000 synthetic events required")
    x, y = generate(n, seed)
    train_end, validation_end = int(n*.6), int(n*.8)
    splits = [(x[:train_end], y[:train_end]), (x[train_end:validation_end], y[train_end:validation_end]),
              (x[validation_end:], y[validation_end:])]
    if any(len(np.unique(labels)) != 2 for _, labels in splits):
        raise ValueError("Every partition must contain both classes")
    train, val, test = splits
    models = {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=seed)),
        "random_forest": RandomForestClassifier(n_estimators=100, max_depth=7, min_samples_leaf=15,
                                                random_state=seed, n_jobs=2),
    }
    results = {}
    for name, model in models.items():
        model.fit(*train)
        threshold = choose_threshold(val[1], model.predict_proba(val[0])[:,1])
        scores = model.predict_proba(test[0])[:,1]
        importance = permutation_importance(model, *test, scoring="average_precision",
                                            random_state=seed, n_repeats=5, n_jobs=1)
        results[name] = {
            **evaluate(test[1], scores, threshold),
            "held_out_permutation_importance": dict(zip(FEATURES, map(float, importance.importances_mean))),
        }
    return {
        "scope": "synthetic-only offline research; no real payment data; no production decisions",
        "seed": seed, "features": FEATURES, "rows": n,
        "data_sha256": hashlib.sha256(x.tobytes() + y.tobytes()).hexdigest(),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
        "split": {name: {"rows": len(labels), "positive_rate": float(labels.mean())}
                  for name, (_, labels) in zip(["train", "validation", "test"], splits)},
        "models": results,
        "limitations": ["synthetic labels; no real-world validity", "chronological synthetic split; not a true temporal dataset",
                        "permutation importance is global, not individual explanations",
                        "device feature is experimental and not currently supplied by SettleFlow",
                        "no deployment or automatic payment decisions"],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=12000)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, default=Path("ml/results/report.json"))
    args = parser.parse_args()
    report = run(args.rows, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    for name, metrics in report["models"].items():
        print(f"{name}: AP={metrics['average_precision']:.4f} F1={metrics['f1']:.4f}")
if __name__ == "__main__":
    main()
