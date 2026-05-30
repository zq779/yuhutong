from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_accessible_resident, get_current_user, require_roles
from app.db.session import get_db
from app.models import FamilyReport, Resident, ShiftReport, User
from app.schemas import (
    FamilyReportGenerateIn,
    FamilyReportOut,
    ShiftReportGenerateIn,
    ShiftReportOut,
)
from app.services.report_service import generate_family_report, generate_shift_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/shift/generate", response_model=ShiftReportOut)
def create_shift_report(
    payload: ShiftReportGenerateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    return generate_shift_report(
        db,
        current_user=current_user,
        shift_name=payload.shift_name,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )


@router.get("/shift", response_model=list[ShiftReportOut])
def list_shift_reports(
    db: Session = Depends(get_db), current_user: User = Depends(require_roles("nurse", "admin"))
):
    return (
        db.query(ShiftReport)
        .filter(ShiftReport.institution_id == current_user.institution_id)
        .order_by(ShiftReport.created_at.desc())
        .limit(50)
        .all()
    )


@router.post("/family/generate", response_model=FamilyReportOut)
def create_family_report(
    payload: FamilyReportGenerateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    resident = get_accessible_resident(db, current_user, payload.resident_id)
    return generate_family_report(
        db, current_user=current_user, resident=resident, visible_to_family=payload.visible_to_family
    )


@router.get("/family", response_model=list[FamilyReportOut])
def list_family_reports(
    resident_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(FamilyReport).join(Resident, Resident.id == FamilyReport.resident_id)
    if current_user.role in {"admin", "nurse"}:
        query = query.filter(Resident.institution_id == current_user.institution_id)
    else:
        query = query.filter(Resident.family_user_id == current_user.id, FamilyReport.visible_to_family.is_(True))
    if resident_id is not None:
        get_accessible_resident(db, current_user, resident_id)
        query = query.filter(FamilyReport.resident_id == resident_id)
    return query.order_by(FamilyReport.created_at.desc()).limit(50).all()
