from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_accessible_resident, get_current_user, require_roles
from app.db.session import get_db
from app.models import Resident, ResidentProfile, User
from app.schemas import ResidentCreate, ResidentOut, ResidentUpdate
from app.services.audit_service import write_audit_log

router = APIRouter(prefix="/residents", tags=["residents"])


@router.get("", response_model=list[ResidentOut])
def list_residents(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    query = db.query(Resident)
    if current_user.role in {"admin", "nurse"}:
        query = query.filter(Resident.institution_id == current_user.institution_id)
    else:
        query = query.filter(Resident.family_user_id == current_user.id)
    return query.order_by(Resident.room_no.asc()).all()


@router.post("", response_model=ResidentOut)
def create_resident(
    payload: ResidentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    data = payload.model_dump()
    resident = Resident(**data, institution_id=current_user.institution_id)
    db.add(resident)
    db.flush()
    db.add(
        ResidentProfile(
            resident_id=resident.id,
            baseline_json={"sample_count": 0},
            risk_tags=[],
            summary="试用期新增老人，个人基线将随护理记录逐步形成。",
        )
    )
    write_audit_log(db, current_user, "create_resident", "resident", resident.id, {"room_no": resident.room_no})
    db.commit()
    db.refresh(resident)
    return resident


@router.put("/{resident_id}", response_model=ResidentOut)
def update_resident(
    resident_id: int,
    payload: ResidentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    resident = get_accessible_resident(db, current_user, resident_id)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(resident, key, value)
    write_audit_log(db, current_user, "update_resident", "resident", resident.id, {"fields": list(data.keys())})
    db.commit()
    db.refresh(resident)
    return resident


@router.get("/{resident_id}", response_model=ResidentOut)
def get_resident(
    resident_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_accessible_resident(db, current_user, resident_id)
