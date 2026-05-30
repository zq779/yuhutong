from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_accessible_resident, get_current_user, require_roles
from app.db.session import get_db
from app.models import AbnormalEvent, Resident, User
from app.schemas import AbnormalEventOut, AbnormalStatusUpdate

router = APIRouter(prefix="/abnormal-events", tags=["abnormal-events"])


@router.get("", response_model=list[AbnormalEventOut])
def list_abnormal_events(
    status: str | None = None,
    resident_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(AbnormalEvent).join(Resident, Resident.id == AbnormalEvent.resident_id)
    if current_user.role in {"admin", "nurse"}:
        query = query.filter(Resident.institution_id == current_user.institution_id)
    else:
        query = query.filter(Resident.family_user_id == current_user.id)
    if status:
        query = query.filter(AbnormalEvent.status == status)
    if resident_id is not None:
        get_accessible_resident(db, current_user, resident_id)
        query = query.filter(AbnormalEvent.resident_id == resident_id)
    return query.order_by(AbnormalEvent.created_at.desc()).limit(100).all()


@router.post("/{event_id}/status", response_model=AbnormalEventOut)
def update_event_status(
    event_id: int,
    payload: AbnormalStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    event = db.query(AbnormalEvent).filter(AbnormalEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="异常事件不存在")
    get_accessible_resident(db, current_user, event.resident_id)
    event.status = payload.status
    db.commit()
    db.refresh(event)
    return event
