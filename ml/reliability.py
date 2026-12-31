"""Synthetic-only calibration and distribution-shift study. No deployed model."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from train import generate, choose_threshold, evaluate, FEATURES

def calibration(y, scores, bins=10):
    y, scores = np.asarray(y), np.asarray(scores)
    if len(y) == 0 or y.shape != scores.shape or bins < 2 or not np.isfinite(scores).all() or np.any((scores < 0)|(scores > 1)):
        raise ValueError("Invalid calibration inputs")
    indices = np.minimum((scores * bins).astype(int), bins - 1)
    records = []
    for i in range(bins):
        selected = indices == i
        if selected.any():
            records.append({"bin": i, "count": int(selected.sum()),
                            "mean_score": float(scores[selected].mean()),
                            "observed_rate": float(y[selected].mean())})
    return {"brier": float(brier_score_loss(y,scores)),
            "ece": sum(x["count"] * abs(x["mean_score"] - x["observed_rate"]) for x in records)/len(y),
            "bins": records}

def run(seed=42, n=12000):
    x,y=generate(n,seed)
    t,v=int(n*.6),int(n*.8)
    model=make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000,random_state=seed))
    model.fit(x[:t],y[:t])
    threshold=choose_threshold(y[t:v],model.predict_proba(x[t:v])[:,1])
    train_prevalence=float(y[:t].mean())
    # Independent invented population; change feature distribution and label mechanism.
    shifted,_=generate(n//5,seed+1)
    shifted[:,0]*=2
    shifted[:,1]+=2
    shifted[:,3]=np.random.default_rng(seed+2).binomial(1,.35,len(shifted))
    amount,count,minutes,device=shifted.T
    latent=-4.1 + .6*np.log1p(amount/100) + .27*count + .95*device + 1.0*((count>=4)&(minutes<3))
    shifted_y=np.random.default_rng(seed+3).binomial(1,1/(1+np.exp(-latent)))
    def panel(features,labels):
        scores=model.predict_proba(features)[:,1]
        return {"rows":len(labels),"positive_rate":float(labels.mean()),
                "metrics":evaluate(labels,scores,threshold),"calibration":calibration(labels,scores),
                "constant_training_prevalence_baseline":{"brier":float(brier_score_loss(labels,np.full(len(labels),train_prevalence))),
                  "average_precision":float(labels.mean())},
                "feature_means":dict(zip(FEATURES,map(float,features.mean(axis=0))))}
    return {"scope":"synthetic stress experiment; not a production model or real-world estimate",
            "seed":seed,"rows":n,"threshold_selected_on_validation":threshold,
            "code_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "training_generator_sha256":hashlib.sha256(Path(__file__).with_name("train.py").read_bytes()).hexdigest(),
            "natural_test":panel(x[v:],y[v:]),"invented_shift":panel(shifted,shifted_y),
            "limitations":["shift is intentionally constructed, not observed real drift",
                           "equal-width ECE is bin-sensitive; empty bins omitted",
                           "no calibration postprocessing or deployment decisions"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("ml/results/reliability.json"))
    args=parser.parse_args()
    report=run()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for key in ("natural_test","invented_shift"):
        p=report[key]
        print(key, "AP",round(p["metrics"]["average_precision"],4),
              "Brier",round(p["calibration"]["brier"],4),"ECE",round(p["calibration"]["ece"],4))

if __name__=="__main__":
    main()
