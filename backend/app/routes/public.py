from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.core.config import settings
from app.core.ratelimit import rate_limit
from app.schemas.checkup import CheckupRequest, CheckupResult, DepartmentContact
from app.schemas.lead import LeadCreate, LeadOut
from app.services import ml_service
from app.models.db_models import Lead

router = APIRouter(prefix="/api/public", tags=["public"])


def _dept_contact() -> DepartmentContact:
    return DepartmentContact(
        name=settings.DEPT_NAME,
        phone=settings.DEPT_PHONE,
        emergency=settings.DEPT_EMERGENCY,
        email=settings.DEPT_EMAIL,
        address=settings.DEPT_ADDRESS,
    )


@router.post("/checkup", response_model=CheckupResult, dependencies=[Depends(rate_limit(20))])
def public_checkup(body: CheckupRequest):
    """Anonymous self-checkup. No data is stored here — storing requires consent via /lead.

    Uses the cardiac-free PUBLIC model (15 features) — laypeople rarely have ECG/angiogram
    numbers, so the model was trained never to depend on them rather than estimating them."""
    result = ml_service.predict_public(body.model_dump())

    if result["predicted_class"] >= 2:
        advice = ("Your result suggests elevated cardiac risk. Please consider contacting "
                  "the cardiology department for a professional checkup. In case of chest "
                  "pain, breathlessness, or other emergency symptoms, use the emergency number now.")
    elif result["predicted_class"] == 1:
        advice = ("Your result suggests mild risk. A routine checkup with the cardiology "
                  "department is recommended.")
    else:
        advice = ("Your result suggests no significant risk. Maintain a healthy lifestyle "
                  "and routine checkups.")

    return CheckupResult(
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
    """
    Save a public checkup as a lead, ONLY if the user consented.
    Without consent, nothing is stored.
    """
    if not body.consented:
        # Honour consent: do not store anything, but return a clean response.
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
