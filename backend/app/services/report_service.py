from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models import AbnormalEvent, FamilyReport, NursingRecord, Resident, ShiftReport, User
from app.services.ai_provider import ai_provider


def _record_payload(record: NursingRecord) -> dict[str, Any]:
    structured = record.structured
    return {
        "record_id": record.id,
        "resident_id": record.resident_id,
        "raw_text": record.raw_text,
        "record_time": record.record_time.isoformat() if record.record_time else None,
        "structured": None
        if not structured
        else {
            "temperature": structured.temperature,
            "blood_pressure": [structured.systolic_bp, structured.diastolic_bp],
            "heart_rate": structured.heart_rate,
            "blood_glucose": structured.blood_glucose,
            "meal_status": structured.meal_status,
            "sleep_status": structured.sleep_status,
            "emotion_status": structured.emotion_status,
            "symptoms": structured.symptoms,
            "action_taken": structured.action_taken,
            "risk_keywords": structured.risk_keywords,
        },
    }


def generate_shift_report(
    db: Session,
    *,
    current_user: User,
    shift_name: str,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
) -> ShiftReport:
    end = end_time or datetime.now(timezone.utc)
    start = start_time or (end - timedelta(hours=12))

    records = (
        db.query(NursingRecord)
        .options(joinedload(NursingRecord.structured), joinedload(NursingRecord.resident))
        .join(Resident, Resident.id == NursingRecord.resident_id)
        .filter(Resident.institution_id == current_user.institution_id)
        .filter(NursingRecord.record_time >= start, NursingRecord.record_time <= end)
        .order_by(NursingRecord.record_time.asc())
        .all()
    )
    events = (
        db.query(AbnormalEvent)
        .filter(AbnormalEvent.created_at >= start, AbnormalEvent.created_at <= end)
        .order_by(AbnormalEvent.created_at.desc())
        .all()
    )
    residents = {r.id: r for r in db.query(Resident).filter(Resident.institution_id == current_user.institution_id).all()}

    payload = {
        "shift_name": shift_name,
        "time_range": {"start": start.isoformat(), "end": end.isoformat()},
        "records": [
            {**_record_payload(row), "resident_name": row.resident.name if row.resident else None}
            for row in records
        ],
        "abnormal_events": [
            {
                "event_id": event.id,
                "resident_id": event.resident_id,
                "resident_name": residents.get(event.resident_id).name if residents.get(event.resident_id) else None,
                "risk_level": event.risk_level,
                "reason": event.reason,
                "suggestions": event.suggestion_json,
                "status": event.status,
                "requires_handover": event.requires_handover,
            }
            for event in events
        ],
    }
    content = ai_provider.generate_shift_report(payload)
    report = ShiftReport(
        institution_id=current_user.institution_id,
        shift_name=shift_name,
        start_time=start,
        end_time=end,
        content=content,
        generated_by=current_user.id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def generate_family_report(
    db: Session,
    *,
    current_user: User,
    resident: Resident,
    visible_to_family: bool = False,
) -> FamilyReport:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    records = (
        db.query(NursingRecord)
        .options(joinedload(NursingRecord.structured))
        .filter(NursingRecord.resident_id == resident.id)
        .filter(NursingRecord.record_time >= since)
        .order_by(NursingRecord.record_time.asc())
        .all()
    )
    events = (
        db.query(AbnormalEvent)
        .filter(AbnormalEvent.resident_id == resident.id)
        .filter(AbnormalEvent.created_at >= since)
        .order_by(AbnormalEvent.created_at.asc())
        .all()
    )
    payload = {
        "resident": {
            "id": resident.id,
            "name": resident.name,
            "age": resident.age,
            "room_no": resident.room_no,
            "care_level": resident.care_level,
        },
        "period": "最近24小时",
        "records": [
            {**_record_payload(row), "resident_name": resident.name}
            for row in records
        ],
        "abnormal_events": [
            {
                "resident_id": resident.id,
                "resident_name": resident.name,
                "risk_level": event.risk_level,
                "reason": event.reason,
                "suggestions": event.suggestion_json,
                "status": event.status,
            }
            for event in events
        ],
        "privacy_constraint": "只面向该老人家属，不透露其他老人信息。",
    }
    content = ai_provider.generate_family_report(payload)
    report = FamilyReport(
        resident_id=resident.id,
        content=content,
        visible_to_family=visible_to_family,
        generated_by=current_user.id,
        confirmed_by=current_user.id if visible_to_family else None,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
