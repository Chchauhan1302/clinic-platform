"""
Train the PUBLIC (cardiac-free) heart-risk model.

The clinical model (`heart_disease_multiclass_model.pkl`) uses all 21 features,
including 6 that require an ECG/angiogram (restecg, exang, oldpeak, slope, ca, thal).
A member of the public running a self-checkup almost never has those numbers, so the
clinical path *estimates* them from a risk score. That estimation is a reasonable
fallback, but a model that was never trained to rely on those fields is more honest
for the public flow.

This script trains a GradientBoostingClassifier on the 15 always-available features
only and saves it as a `(model, scaler)` tuple — the SAME shape the app expects, so
`ml_service` loads and uses it identically.

Run inside the backend container (it has the deps + the CSV via the bind mount):
    docker compose exec backend python app/ml/train_public_model.py

Deterministic (random_state=42). Re-run anytime to regenerate the .pkl.
"""
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.metrics import accuracy_score, classification_report

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "heart_disease_real_patients.csv")
OUT = os.path.join(HERE, "heart_disease_public_model.pkl")

# The 15 features a layperson can answer without an ECG/angiogram — i.e. the full
# 21-feature order MINUS (restecg, exang, oldpeak, slope, ca, thal). Order is fixed
# and mirrored by PUBLIC_FEATURE_COLUMNS in app/services/ml_service.py.
PUBLIC_FEATURE_COLUMNS = [
    "age", "sex", "cp", "trestbps", "chol", "fbs", "thalach",
    "smoking_status", "alcohol_consumption", "physical_activity",
    "diet_quality", "family_history", "stress_level", "sleep_hours", "bmi",
]


def _make_model():
    # Heavily regularised: with only ~600 rows, 4 imbalanced classes and 15 features
    # (no strong cardiac signal), depth-2 stumps + large leaves curb the train/val gap.
    return GradientBoostingClassifier(
        n_estimators=300, learning_rate=0.04, max_depth=2, subsample=0.7,
        min_samples_leaf=30, max_features="sqrt",
        n_iter_no_change=12, validation_fraction=0.12, tol=1e-4, random_state=42,
    )


def main():
    df = pd.read_csv(CSV)
    X = df[PUBLIC_FEATURE_COLUMNS]
    y = df["target"].astype(int)
    print(f"Loaded {len(df)} patients · {len(PUBLIC_FEATURE_COLUMNS)} public features · "
          f"classes {sorted(y.unique())}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )

    scaler = StandardScaler().fit(X_train)
    X_train_s = scaler.transform(X_train)
    X_test_s = scaler.transform(X_test)

    # ── 5-fold CV on the training set (to watch the generalisation gap) ──────────
    print("\n=== 5-Fold Stratified CV ===")
    kf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    tr_scores, val_scores = [], []
    for fold, (tr, val) in enumerate(kf.split(X_train_s, y_train)):
        clf = _make_model()
        clf.fit(X_train_s[tr], y_train.iloc[tr],
                sample_weight=compute_sample_weight("balanced", y_train.iloc[tr]))
        tr_scores.append(accuracy_score(y_train.iloc[tr], clf.predict(X_train_s[tr])))
        val_scores.append(accuracy_score(y_train.iloc[val], clf.predict(X_train_s[val])))
        print(f"  Fold {fold+1}: train={tr_scores[-1]:.3f}  val={val_scores[-1]:.3f}  trees={clf.n_estimators_}")
    print(f"CV Val : {np.mean(val_scores)*100:.1f}% +/- {np.std(val_scores)*100:.1f}%")
    print(f"CV Gap : {(np.mean(tr_scores)-np.mean(val_scores))*100:.1f}%")

    # ── Final fit on all training rows, evaluate on the held-out 20% ────────────
    model = _make_model()
    model.fit(X_train_s, y_train, sample_weight=compute_sample_weight("balanced", y_train))
    print(f"\nEarly stopping used {model.n_estimators_} trees")

    y_pred = model.predict(X_test_s)
    print(f"\nHoldout accuracy: {accuracy_score(y_test, y_pred)*100:.1f}%")
    print(classification_report(y_test, y_pred, digits=3,
          target_names=["No disease", "Angina", "CAD", "MI"]))

    joblib.dump((model, scaler), OUT)
    print(f"Saved (model, scaler) -> {OUT}")


if __name__ == "__main__":
    main()
