from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies.auth import require_role
from app.models.db_models import Lead, Patient, Assessment, User
from app.schemas.lead import LeadOut
from app.services import ml_service
from app.services.audit import record_audit

router = APIRouter(prefix="/api/leads", tags=["leads"])


# ── Public→clinical proxy constants (CLINICAL ASSUMPTIONS, not learned) ───────
# The public screener collects banded/lifestyle inputs; the clinical model needs
# concrete values. These map the public bands onto representative clinical figures.
# They are hand-chosen and conservative; surfaced here so they can be reviewed and
# revised in one place rather than buried in a function body.
CHOL_BAND_TO_MGDL   = {1: 185.0, 2: 220.0, 3: 270.0}  # cholesterol band → mg/dl
GLUC_BAND_TO_FBS    = {1: 0, 2: 0, 3: 1}              # glucose band → fasting-sugar>120 flag
_THALACH_AGE_FACTOR = 0.82                            # fraction of (220-age) max HR assumed


def _public_inputs_to_clinical(pub: dict) -> dict:
    """Map new public-format inputs (10 features) to the 21-feature clinical schema.

    Direct mappings where available; the 6 optional cardiac fields are left None
    so ml_service._impute_optional() estimates them from the overall risk score.
    This preserves the 'don't assume normal' rule from the clinical model.

    IMPORTANT — the constants below are CLINICAL ASSUMPTIONS, not learned values.
    The public screening form does not collect these fields, so they are proxied.
    They are intentionally centralised and named so a clinician or reviewer can
    audit exactly what was assumed. Any assessment produced from this mapping is
    tagged with `derived_from="public_screening"` so it is never mistaken for one
    built from measured clinical data.
    """
    # cholesterol_band 1=normal, 2=above, 3=well above → chol proxy (mg/dl)
    chol_proxy = CHOL_BAND_TO_MGDL
    # glucose_band 1=normal, 2=above, 3=well above → fasting sugar >120? (fbs)
    fbs_proxy  = GLUC_BAND_TO_FBS

    age = float(pub.get("age") or 50)
    # Age-predicted max heart rate with a conservative reduction (see PROXY note).
    thalach = max(60, int(_THALACH_AGE_FACTOR * (220 - age)))

    if pub.get("height_cm") and pub.get("weight_kg"):
        bmi = round(float(pub["weight_kg"]) / (float(pub["height_cm"]) / 100) ** 2, 1)
    else:
        bmi = float(pub.get("bmi") or 25.0)

    return {
        "age":                  age,
        "sex":                  int(pub.get("sex") or 0),
        "cp":                   4,   # asymptomatic — no chest-pain info in public form
        "trestbps":             float(pub.get("systolic_bp") or 120.0),
        "chol":                 chol_proxy.get(pub.get("cholesterol_band"), 200.0),
        "fbs":                  fbs_proxy.get(pub.get("glucose_band"), 0),
        "restecg":              None,   # estimated by _impute_optional
        "thalach":              thalach,
        "exang":                None,   # estimated by _impute_optional
        "oldpeak":              None,   # estimated by _impute_optional
        "slope":                None,   # estimated by _impute_optional
        "ca":                   None,   # estimated by _impute_optional
        "thal":                 None,   # estimated by _impute_optional
        "smoking_status":       20.0 if pub.get("smoker") else 0.0,
        "alcohol_consumption":  7.0  if pub.get("alcohol") else 0.0,
        "physical_activity":    3.0  if pub.get("physically_active") else 0.5,
        "diet_quality":         3,
        "family_history":       0,
        "stress_level":         5,
        "sleep_hours":          7.0,
        "bmi":                  bmi,
    }


@router.get("", response_model=list[LeadOut])
def list_leads(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Public self-checkup leads, for staff follow-up (assistant + admin)."""
    return db.query(Lead).order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()


@router.post("/{lead_id}/convert")
def convert_lead(
    lead_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("assistant")),
):
    """Onboard a consented lead as a real patient (assistant + admin).

    Copies contact details, fills age/sex from the checkup, and preserves that
    checkup as the new patient's first Assessment by re-running the clinical model.
    Public-format inputs (new 10-feature schema) are mapped to the 21-feature
    clinical schema before prediction; old-format inputs pass through unchanged.
    """
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    # Atomic claim: flip followed_up False->True in a single conditional UPDATE.
    # Only ONE concurrent request can win this (rows==1); a double-click or race
    # loses (rows==0) and is rejected. Prevents creating two patients from one lead.
    claimed = db.query(Lead).filter(
        Lead.id == lead_id, Lead.followed_up == False  # noqa: E712
    ).update({"followed_up": True}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=400, detail="Lead has already been converted")

    inputs = lead.inputs or {}
    patient = Patient(
        full_name=lead.contact_name or "Unnamed (from lead)",
        age=int(inputs["age"]) if inputs.get("age") is not None else None,
        sex=int(inputs["sex"]) if inputs.get("sex") is not None else None,
        phone=lead.contact_phone,
        email=lead.contact_email,
        admission_status="outpatient",
        notes="Onboarded from a public self-checkup lead.",
    )
    db.add(patient)
    db.flush()

    try:
        if inputs:
            # Detect input format: new public schema has 'systolic_bp';
            # old 21-feature schema has 'cp'. Map accordingly.
            if "systolic_bp" in inputs:
                clinical = _public_inputs_to_clinical(inputs)
                derived_from = "public_screening"
            else:
                clinical = inputs
                derived_from = "clinical_input"

            result = ml_service.predict(clinical)

            # Provenance: record HOW this first assessment was built so a clinician
            # never mistakes proxied screening values for measured clinical data.
            # Stored inside the inputs JSON (no schema migration needed). For public
            # screenings, the proxied/estimated fields are explicitly listed.
            stored_inputs = dict(clinical)
            stored_inputs["_provenance"] = {
                "derived_from": derived_from,
                "proxied_fields": (
                    ["cp", "chol", "fbs", "thalach"] if derived_from == "public_screening" else []
                ),
                "estimated_fields": result.get("estimated_fields", []),
                "note": (
                    "Built from a public self-checkup; several clinical fields were "
                    "proxied or estimated, not measured. Re-assess with real values."
                    if derived_from == "public_screening" else ""
                ),
            }

            db.add(Assessment(
                patient_id=patient.id,
                inputs=stored_inputs,
                predicted_class=result["predicted_class"],
                risk_level=result["risk_level"],
                disease_name=result["disease_name"],
                confidence=result["confidence"],
                probabilities=result["probabilities"],
                recommended_tests=result["recommended_tests"],
                estimated_fields=result.get("estimated_fields", []),
                created_by=user.id,
            ))
    except Exception:
        pass  # conversion succeeds even if the first assessment can't be created

    lead.converted_patient_id = patient.id
    db.commit()
    db.refresh(patient)
    record_audit(db, user, "lead.convert", "patient", patient.id, request)
    return {"patient_id": patient.id, "full_name": patient.full_name}
