import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_accessible_resident, get_current_user, require_roles
from app.core.config import settings
from app.db.session import get_db
from app.models import NursingRecord, Resident, User
from app.schemas import NursingRecordOut, NursingRecordTextIn, RecordProcessOut
from app.services.ai_provider import ai_provider
from app.services.nursing_service import create_record_with_ai

router = APIRouter(prefix="/records", tags=["records"])


@router.get("", response_model=list[NursingRecordOut])
def list_records(
    resident_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = (
        db.query(NursingRecord)
        .options(joinedload(NursingRecord.structured), joinedload(NursingRecord.abnormal_events))
        .join(Resident, Resident.id == NursingRecord.resident_id)
    )
    if current_user.role in {"admin", "nurse"}:
        query = query.filter(Resident.institution_id == current_user.institution_id)
    else:
        from app.core.config import settings
        if not settings.allow_family_raw_records:
            return []
        query = query.filter(Resident.family_user_id == current_user.id)
    if resident_id is not None:
        get_accessible_resident(db, current_user, resident_id)
        query = query.filter(NursingRecord.resident_id == resident_id)
    return query.order_by(NursingRecord.record_time.desc()).limit(100).all()


@router.post("/text", response_model=RecordProcessOut)
def create_text_record(
    payload: NursingRecordTextIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    resident = get_accessible_resident(db, current_user, payload.resident_id)
    record, structured, abnormal_event = create_record_with_ai(
        db,
        resident=resident,
        nurse=current_user,
        raw_text=payload.raw_text,
        source="text",
        record_time=payload.record_time,
        confirm_after_ai=payload.confirm_after_ai,
    )
    db.refresh(record)
    return {"record": record, "structured": structured, "abnormal_event": abnormal_event}


@router.post("/audio", response_model=RecordProcessOut)
def create_audio_record(
    resident_id: int = Form(...),
    record_time: datetime | None = Form(None),
    confirm_after_ai: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("nurse", "admin")),
):
    resident = get_accessible_resident(db, current_user, resident_id)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in settings.allowed_audio_suffix_list:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"仅支持以下音频格式：{', '.join(settings.allowed_audio_suffix_list)}",
        )
    file.file.seek(0, os.SEEK_END)
    size = file.file.tell()
    file.file.seek(0)
    if size > settings.max_audio_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"音频文件不能超过{settings.max_audio_upload_mb}MB",
        )

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex}{suffix}"
    target_path = upload_dir / safe_filename
    with target_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    transcript = ai_provider.transcribe_audio(str(target_path))
    record, structured, abnormal_event = create_record_with_ai(
        db,
        resident=resident,
        nurse=current_user,
        raw_text=transcript,
        source="audio",
        audio_path=os.path.relpath(target_path, Path.cwd()),
        record_time=record_time,
        confirm_after_ai=confirm_after_ai,
    )
    db.refresh(record)
    return {"record": record, "structured": structured, "abnormal_event": abnormal_event}
