from fastapi import APIRouter, Depends
from app.core.config import settings
from app.core.ratelimit import rate_limit
from app.schemas.checkup import (
    PublicCheckupRequest, PublicCheckupResult,
    DepartmentContact,
)
from app.schemas.lead import LeadCreate, LeadOut
from app.services import ml_service
from app.models.db_models import Lead
from app.database import get_db
from fastapi import HTTPException
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/public", tags=["public"])


def _dept_contact() -> DepartmentContact:
    return DepartmentContact(
        name=settings.DEPT_NAME,
        phone=settings.DEPT_PHONE,
        emergency=settings.DEPT_EMERGENCY,
        email=settings.DEPT_EMAIL,
        address=settings.DEPT_ADDRESS,
    )


@router.post("/checkup", response_model=PublicCheckupResult, dependencies=[Depends(rate_limit(20))])
def public_checkup(body: PublicCheckupRequest):
    """Anonymous cardiovascular risk self-checkup. No data is stored here.

    Uses the public calibrated risk-tier model (10 objective features, no ECG/angiogram).
    Returns Low/Medium/High tier + calibrated probability — a population risk estimate,
    not a clinical diagnosis. Storing requires explicit consent via POST /lead.
    """
    bmi = round(body.weight_kg / (body.height_cm / 100) ** 2, 2)

    inputs = {
        "age":               body.age,
        "sex":               body.sex,
        "bmi":               bmi,
        "systolic_bp":       body.systolic_bp,
        "diastolic_bp":      body.diastolic_bp,
        "cholesterol_band":  body.cholesterol_band,
        "glucose_band":      body.glucose_band,
        "smoker":            body.smoker,
        "alcohol":           body.alcohol,
        "physically_active": body.physically_active,
    }

    result = ml_service.predict_public(inputs)

    if result["risk_tier"] == 2:
        advice = (
            "Your result suggests elevated cardiovascular risk. Please contact the "
            "cardiology department for a professional assessment. In case of chest pain, "
            "breathlessness, or other emergency symptoms, use the emergency number now."
        )
    elif result["risk_tier"] == 1:
        advice = (
            "Your result suggests moderate cardiovascular risk. A routine checkup with "
            "your GP or the cardiology department is recommended."
        )
    else:
        advice = (
            "Your result suggests low cardiovascular risk. Maintain a healthy lifestyle "
            "and keep up with routine checkups."
        )

    return PublicCheckupResult(
        **result,
        department_contact=_dept_contact(),
        advice=advice,
    )


@router.get("/department", response_model=DepartmentContact)
def department_info():
    """Expose department contact info directly (used by the result screen)."""
    return _dept_contact()


@router.post("/lead", response_model=LeadOut, dependencies=[Depends(rate_limit(10))])
def create_lead(body: LeadCreate, db: Session = Depends(get_db)):
    """Save a public checkup as a lead, ONLY if the user consented.
    Without consent, nothing is stored.
    """
    if not body.consented:
        raise HTTPException(status_code=400, detail="Consent is required to save contact details")

    lead = Lead(
        consented=True,
        contact_name=body.contact_name,
        contact_phone=body.contact_phone,
        contact_email=body.contact_email,
        predicted_class=body.predicted_class,
        risk_level=body.risk_level,
        disease_name=body.disease_name,
        confidence=body.confidence,
        inputs=body.inputs,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead
