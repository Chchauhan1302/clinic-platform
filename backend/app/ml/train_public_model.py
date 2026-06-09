"""
Train the PUBLIC cardiovascular-risk screener.

Uses the cleaned Kaggle Cardiovascular Disease dataset (~70k rows) to train
a calibrated binary classifier (HistGradientBoosting + isotonic calibration),
then maps the calibrated probability to Low / Medium / High risk tiers.

This replaces the old approach of amputating cardiac features from the 746-row
clinical file — a task that was unlearnable because the cardiac features ARE
the diagnosis. Using a real population dataset with learnable risk factors
(BP, cholesterol, BMI, glucose, lifestyle) yields ROC-AUC ~0.80 vs the
old ~52% accuracy on a majority-class baseline.

Prereq: run prepare_public_dataset.py first.

Run inside the backend container:
    docker compose exec backend python app/ml/prepare_public_dataset.py
    docker compose exec backend python app/ml/train_public_model.py

Saves (model, scaler) to heart_disease_public_model.pkl  — same tuple shape the
app expects, so ml_service loads it identically. Deterministic (random_state=42).
"""
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    roc_auc_score, average_precision_score,
    classification_report, confusion_matrix,
)

HERE = os.path.dirname(os.path.abspath(__file__))
CSV  = os.path.join(HERE, "public_risk_dataset.csv")
OUT  = os.path.join(HERE, "heart_disease_public_model.pkl")

# Feature order is fixed — must match PUBLIC_FEATURE_COLUMNS in ml_service.py.
PUBLIC_FEATURE_COLUMNS = [
    "age", "sex", "bmi", "systolic_bp", "diastolic_bp",
    "cholesterol_band", "glucose_band", "smoker", "alcohol", "physically_active",
]

# Probability cut-points for the 3 risk tiers — mirrored as constants in ml_service.py.
# Tuned for screening sensitivity: err toward flagging, not dismissing.
TIER_LOW_MAX = 0.30   # P < 0.30   → Low    (tier 0)
TIER_MED_MAX = 0.55   # P < 0.55   → Medium (tier 1); P ≥ 0.55 → High (tier 2)


def main():
    df = pd.read_csv(CSV)
    X  = df[PUBLIC_FEATURE_COLUMNS]
    y  = df["cardio"].astype(int)
    print(f"Loaded {len(df)} rows · {len(PUBLIC_FEATURE_COLUMNS)} features")
    print(f"Target balance: {dict(y.value_counts().sort_index())}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )

    scaler    = StandardScaler().fit(X_train)
    X_tr_s    = scaler.transform(X_train)
    X_te_s    = scaler.transform(X_test)

    # HistGradientBoosting (fast, sklearn 1.x native) with built-in early stopping,
    # then wrapped in 5-fold isotonic calibration for reliable probability estimates.
    base = HistGradientBoostingClassifier(
        max_iter=500,
        max_depth=5,
        learning_rate=0.05,
        min_samples_leaf=20,
        early_stopping=True,
        n_iter_no_change=20,
        validation_fraction=0.10,
        random_state=42,
    )
    model = CalibratedClassifierCV(base, cv=5, method="isotonic")
    print("\nFitting calibrated model (5-fold isotonic) …")
    model.fit(X_tr_s, y_train)

    proba = model.predict_proba(X_te_s)[:, 1]
    roc   = roc_auc_score(y_test, proba)
    prc   = average_precision_score(y_test, proba)
    print(f"\nROC-AUC : {roc:.4f}")
    print(f"PR-AUC  : {prc:.4f}")

    # Tier distribution and disease rates on the test set
    tiers = np.where(proba < TIER_LOW_MAX, 0, np.where(proba < TIER_MED_MAX, 1, 2))
    print(f"\nTier distribution on test set (n={len(y_test)}):")
    for t, label in [(0, "Low"), (1, "Medium"), (2, "High")]:
        mask = tiers == t
        if mask.sum() > 0:
            rate = y_test.values[mask].mean()
            print(f"  Tier {t} ({label:6s}): n={mask.sum():5d}  actual_disease_rate={rate:.3f}")

    y_hard = (proba >= 0.5).astype(int)
    print(f"\nClassification at 0.50 cut-point:")
    print(classification_report(y_test, y_hard, target_names=["No CVD", "CVD"], digits=3))
    print(f"Confusion matrix:\n{confusion_matrix(y_test, y_hard)}")

    joblib.dump((model, scaler), OUT)
    print(f"\nSaved (model, scaler) → {OUT}")


if __name__ == "__main__":
    main()
