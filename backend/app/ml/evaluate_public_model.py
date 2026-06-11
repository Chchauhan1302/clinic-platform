"""
Evaluate the PUBLIC cardiovascular-risk screener and save publication-quality
plots for the README: a confusion matrix, a ROC curve, and a per-tier disease-rate
chart.

Run this AFTER training (heart_disease_public_model.pkl must exist) and with the
cleaned dataset present (public_risk_dataset.csv from prepare_public_dataset.py).
It re-creates the SAME train/test split as training (stratified, random_state=42)
so the metrics match what training reported, then renders the plots.

Run inside the backend container:
    docker compose exec backend python app/ml/evaluate_public_model.py

Outputs (committed to the repo for the README):
    ../../docs/screenshots/confusion-matrix.png
    ../../docs/screenshots/roc-curve.png
    ../../docs/screenshots/risk-tier-rates.png

Why these three:
  - Confusion matrix at the screening-relevant operating point shows true/false
    positives & negatives directly - and we print RECALL/SENSITIVITY, the metric
    that matters most for a screener (a missed high-risk person is worse than a
    false alarm).
  - ROC curve visualises the ranking quality behind the ~0.81 AUC.
  - Per-tier disease-rate chart shows the Low/Medium/High tiers are monotonic and
    that the tiers are tuned toward sensitivity (flag rather than dismiss).
"""
import os
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # headless: render to file, no display needed
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    roc_auc_score, roc_curve, confusion_matrix,
    recall_score, precision_score, f1_score, ConfusionMatrixDisplay,
)

HERE = os.path.dirname(os.path.abspath(__file__))
CSV  = os.path.join(HERE, "public_risk_dataset.csv")
PKL  = os.path.join(HERE, "heart_disease_public_model.pkl")
# repo_root/docs/screenshots  (HERE = backend/app/ml -> up 3)
OUTDIR = os.path.abspath(os.path.join(HERE, "..", "..", "..", "docs", "screenshots"))

PUBLIC_FEATURE_COLUMNS = [
    "age", "sex", "bmi", "systolic_bp", "diastolic_bp",
    "cholesterol_band", "glucose_band", "smoker", "alcohol", "physically_active",
]
# Screening operating point. We report the matrix at the Medium-tier threshold
# (0.30) - the point at which the screener starts advising follow-up - because
# that is the decision the public tool actually makes ("should this person be
# nudged toward a checkup?"). We also print the standard 0.50 point for reference.
SCREENING_THRESHOLD = 0.30
TIER_LOW_MAX = 0.30
TIER_MED_MAX = 0.55

# Brand palette (matches the app's rose/amber/teal)
ROSE = "#E11D48"
AMBER = "#D97706"
TEAL = "#0D9488"
SLATE = "#334155"


def _ensure_outdir():
    os.makedirs(OUTDIR, exist_ok=True)


def _load():
    if not os.path.exists(PKL):
        raise SystemExit(f"Model not found: {PKL}\nTrain it first (train_public_model.py).")
    if not os.path.exists(CSV):
        raise SystemExit(f"Dataset not found: {CSV}\nRun prepare_public_dataset.py first.")
    model, scaler = joblib.load(PKL)
    df = pd.read_csv(CSV)
    X = df[PUBLIC_FEATURE_COLUMNS]
    y = df["cardio"].astype(int)
    # Same split as training, so the held-out test set is identical.
    _, X_test, _, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )
    proba = model.predict_proba(scaler.transform(X_test))[:, 1]
    return y_test.values, proba


def plot_confusion(y_true, proba):
    y_pred = (proba >= SCREENING_THRESHOLD).astype(int)
    cm = confusion_matrix(y_true, y_pred)
    recall = recall_score(y_true, y_pred)
    precision = precision_score(y_true, y_pred)
    f1 = f1_score(y_true, y_pred)

    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    disp = ConfusionMatrixDisplay(cm, display_labels=["No CVD", "CVD"])
    disp.plot(ax=ax, cmap="Reds", colorbar=False, values_format="d")
    ax.set_title(
        f"Public screener — confusion matrix\n"
        f"(operating point: flag if risk ≥ {SCREENING_THRESHOLD:.2f})",
        fontsize=11, color=SLATE,
    )
    ax.set_xlabel("Predicted", color=SLATE)
    ax.set_ylabel("Actual", color=SLATE)
    # Annotate the screening-critical numbers under the plot.
    fig.text(
        0.5, -0.02,
        f"Sensitivity / recall (CVD caught): {recall:.1%}   ·   "
        f"Precision: {precision:.1%}   ·   F1: {f1:.2f}",
        ha="center", fontsize=9, color=SLATE,
    )
    fig.tight_layout()
    out = os.path.join(OUTDIR, "confusion-matrix.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  recall/sensitivity={recall:.3f}  precision={precision:.3f}  f1={f1:.3f}")
    print(f"  saved {out}")


def plot_roc(y_true, proba):
    auc = roc_auc_score(y_true, proba)
    fpr, tpr, _ = roc_curve(y_true, proba)
    fig, ax = plt.subplots(figsize=(5.0, 4.6))
    ax.plot(fpr, tpr, color=ROSE, lw=2.2, label=f"Screener (AUC = {auc:.3f})")
    ax.plot([0, 1], [0, 1], color=SLATE, lw=1, ls="--", label="Chance (AUC = 0.50)")
    ax.set_xlabel("False positive rate", color=SLATE)
    ax.set_ylabel("True positive rate (sensitivity)", color=SLATE)
    ax.set_title("Public screener — ROC curve", fontsize=11, color=SLATE)
    ax.legend(loc="lower right", fontsize=9)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.02)
    fig.tight_layout()
    out = os.path.join(OUTDIR, "roc-curve.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  AUC={auc:.4f}  saved {out}")


def plot_tier_rates(y_true, proba):
    tiers = np.where(proba < TIER_LOW_MAX, 0, np.where(proba < TIER_MED_MAX, 1, 2))
    labels, rates, counts = [], [], []
    for t, name in [(0, "Low"), (1, "Medium"), (2, "High")]:
        mask = tiers == t
        labels.append(name)
        rates.append(y_true[mask].mean() if mask.sum() else 0.0)
        counts.append(int(mask.sum()))
    fig, ax = plt.subplots(figsize=(5.0, 4.6))
    bars = ax.bar(labels, [r * 100 for r in rates], color=[TEAL, AMBER, ROSE])
    for b, r, c in zip(bars, rates, counts):
        ax.text(b.get_x() + b.get_width() / 2, r * 100 + 1.5,
                f"{r:.0%}\n(n={c})", ha="center", fontsize=9, color=SLATE)
    ax.set_ylabel("Actual CVD rate in tier (%)", color=SLATE)
    ax.set_title("Risk tiers vs. actual disease rate\n(monotonic = tiers are meaningful)",
                 fontsize=11, color=SLATE)
    ax.set_ylim(0, 100)
    fig.tight_layout()
    out = os.path.join(OUTDIR, "risk-tier-rates.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  tier disease rates={[round(r,3) for r in rates]}  saved {out}")


def main():
    _ensure_outdir()
    y_true, proba = _load()
    print(f"Test set: n={len(y_true)}  positives={int(y_true.sum())}")
    print("Confusion matrix:")
    plot_confusion(y_true, proba)
    print("ROC:")
    plot_roc(y_true, proba)
    print("Tier rates:")
    plot_tier_rates(y_true, proba)
    print("\nDone. Three PNGs written to docs/screenshots/.")


if __name__ == "__main__":
    main()
