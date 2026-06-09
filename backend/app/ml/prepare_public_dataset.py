"""
Clean and harmonise the Kaggle Cardiovascular Disease dataset for public-risk-model training.

Source : backend/app/ml/cardio_train.csv  (semicolon-delimited, ~70 000 rows, git-ignored)
Output : backend/app/ml/public_risk_dataset.csv (tidy, git-ignored)

Raw columns: id, age (days), gender (1=male, 2=female), height (cm), weight (kg),
             ap_hi (systolic BP), ap_lo (diastolic BP), cholesterol (1/2/3),
             gluc (1/2/3), smoke, alco, active, cardio (binary target)

Cleaning applied:
  - Remove implausible systolic BP  : ap_hi  < 60  or ap_hi  > 250
  - Remove implausible diastolic BP : ap_lo  < 40  or ap_lo  > 200
  - Remove pulse-pressure <= 0      : ap_hi <= ap_lo  (data-entry error)
  - Remove implausible BMI          : bmi < 10 or bmi > 60

Run inside the backend container (same Python env as training):
    docker compose exec backend python app/ml/prepare_public_dataset.py
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW  = os.path.join(HERE, "cardio_train.csv")
OUT  = os.path.join(HERE, "public_risk_dataset.csv")

OUTPUT_COLUMNS = [
    "age", "sex", "bmi", "systolic_bp", "diastolic_bp",
    "cholesterol_band", "glucose_band", "smoker", "alcohol",
    "physically_active", "cardio",
]


def main():
    df = pd.read_csv(RAW, sep=";")
    print(f"Raw rows: {len(df)}")

    # Derive features
    df["age"] = (df["age"] / 365.25).round(1)                    # days → years
    df["bmi"] = (df["weight"] / (df["height"] / 100) ** 2).round(2)
    df["sex"] = df["gender"].map({1: 1, 2: 0})                   # 1=male, 2=female → 1/0

    df.rename(columns={
        "ap_hi":       "systolic_bp",
        "ap_lo":       "diastolic_bp",
        "cholesterol": "cholesterol_band",
        "gluc":        "glucose_band",
        "smoke":       "smoker",
        "alco":        "alcohol",
        "active":      "physically_active",
    }, inplace=True)

    # Drop outliers
    before = len(df)
    df = df[
        (df["systolic_bp"]  >= 60)  & (df["systolic_bp"]  <= 250) &
        (df["diastolic_bp"] >= 40)  & (df["diastolic_bp"] <= 200) &
        (df["systolic_bp"]  >  df["diastolic_bp"]) &
        (df["bmi"]          >= 10)  & (df["bmi"]          <= 60)  &
        (df["age"]          >= 10)
    ]
    print(f"After cleaning: {len(df)} rows (removed {before - len(df)})")

    df = df[OUTPUT_COLUMNS].reset_index(drop=True)
    df.to_csv(OUT, index=False)
    print(f"Saved → {OUT}")
    print(f"\nTarget balance:\n{df['cardio'].value_counts().sort_index()}")
    print(f"\nFeature summary:\n{df.drop(columns='cardio').describe().round(2)}")


if __name__ == "__main__":
    main()
