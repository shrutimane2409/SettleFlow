# Synthetic fraud model experiment

This is an isolated research prototype, not a deployed risk model. It trains logistic regression and random forest using 12,000 invented payment events and noisy synthetic labels. It does not read payment databases or use personal information.

Run from repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r ml/requirements.txt
python -m unittest discover -s ml -p 'test_*.py'
python ml/train.py
```

The chronological 60/20/20 synthetic partition fits models on training data, selects a decision threshold on validation data, and reports held-out metrics on test data. Report includes seed, data/code fingerprints, runtime and global permutation importance. No model is deployed or allowed to decide payments.

## Reproduced local result

See [seed 42 evidence](evidence/synthetic-seed42.json). Test set: 2,400 events, 172 simulated positives (7.17%).

| Model | Average precision | ROC AUC | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Logistic regression | 0.2118 | 0.7186 | 0.2227 | 0.3198 | 0.2625 |
| Random forest | 0.2061 | 0.7173 | 0.2514 | 0.2674 | 0.2592 |

The simpler model slightly wins on average precision and F1. Neither is ready for real decisions. Reported figures are only a test of experiment mechanics and generalization to this synthetic generator, not evidence of real fraud-detection quality.

## Integration roadmap

SettleFlow's `FraudScorer` already accepts a model probability. First choose a legitimate labeled dataset with a feature contract matching inference. Add an out-of-process shadow scorer (no payment decision changes), explicit model/version provenance, timeout/fallback to existing rules, and monitored comparisons. Evaluate leakage, drift, calibration, class-specific metrics and costs before enabling decision influence. The new-device feature is experimental and unavailable in current payment input.

MLflow, XGBoost and SHAP are possible follow-ups; this experiment uses the installed scikit-learn stack and permutation importance instead. No claims of those tools being used yet.
