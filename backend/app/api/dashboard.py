from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import AbnormalEvent, NursingRecord, Resident, User
from app.schemas import DashboardOverview

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverview)
def overview(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    today_start = datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)

    resident_query = db.query(Resident)
    record_query = db.query(NursingRecord).join(Resident, Resident.id == NursingRecord.resident_id)
    event_query = db.query(AbnormalEvent).join(Resident, Resident.id == AbnormalEvent.resident_id)

    if current_user.role in {"admin", "nurse"}:
        resident_query = resident_query.filter(Resident.institution_id == current_user.institution_id)
        record_query = record_query.filter(Resident.institution_id == current_user.institution_id)
        event_query = event_query.filter(Resident.institution_id == current_user.institution_id)
    else:
        resident_query = resident_query.filter(Resident.family_user_id == current_user.id)
        record_query = record_query.filter(Resident.family_user_id == current_user.id)
        event_query = event_query.filter(Resident.family_user_id == current_user.id)

    return {
        "resident_count": resident_query.count(),
        "today_record_count": record_query.filter(NursingRecord.record_time >= today_start).count(),
        "pending_abnormal_count": event_query.filter(AbnormalEvent.status == "pending").count(),
        "high_risk_count": event_query.filter(AbnormalEvent.risk_level == "high").count(),
    }
