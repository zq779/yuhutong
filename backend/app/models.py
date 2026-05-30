from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)  # nurse/admin/family
    institution_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    nursing_records: Mapped[list["NursingRecord"]] = relationship(back_populates="nurse")


class Resident(Base, TimestampMixin):
    __tablename__ = "residents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    institution_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(20), nullable=False)
    room_no: Mapped[str] = mapped_column(String(40), nullable=False)
    diseases: Mapped[list] = mapped_column(JSON, default=list)
    allergy_history: Mapped[list] = mapped_column(JSON, default=list)
    family_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    care_level: Mapped[str] = mapped_column(String(40), default="二级护理")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    profile: Mapped["ResidentProfile"] = relationship(back_populates="resident", uselist=False)
    records: Mapped[list["NursingRecord"]] = relationship(back_populates="resident")


class ResidentProfile(Base, TimestampMixin):
    __tablename__ = "resident_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resident_id: Mapped[int] = mapped_column(Integer, ForeignKey("residents.id"), unique=True, index=True)
    baseline_json: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_tags: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    resident: Mapped[Resident] = relationship(back_populates="profile")


class NursingRecord(Base, TimestampMixin):
    __tablename__ = "nursing_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resident_id: Mapped[int] = mapped_column(Integer, ForeignKey("residents.id"), index=True, nullable=False)
    nurse_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    audio_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(30), default="text")  # text/audio/asr
    record_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    resident: Mapped[Resident] = relationship(back_populates="records")
    nurse: Mapped[User] = relationship(back_populates="nursing_records")
    structured: Mapped["StructuredRecord"] = relationship(back_populates="record", uselist=False)
    abnormal_events: Mapped[list["AbnormalEvent"]] = relationship(back_populates="record")


class StructuredRecord(Base, TimestampMixin):
    __tablename__ = "structured_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(Integer, ForeignKey("nursing_records.id"), unique=True, index=True)
    resident_id: Mapped[int] = mapped_column(Integer, ForeignKey("residents.id"), index=True)

    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    systolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diastolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    heart_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blood_glucose: Mapped[float | None] = mapped_column(Float, nullable=True)

    meal_status: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sleep_status: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emotion_status: Mapped[str | None] = mapped_column(String(120), nullable=True)
    symptoms: Mapped[list] = mapped_column(JSON, default=list)
    action_taken: Mapped[list] = mapped_column(JSON, default=list)
    risk_keywords: Mapped[list] = mapped_column(JSON, default=list)
    original_time_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    ai_raw_json: Mapped[dict] = mapped_column(JSON, default=dict)

    record: Mapped[NursingRecord] = relationship(back_populates="structured")


class AbnormalEvent(Base, TimestampMixin):
    __tablename__ = "abnormal_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resident_id: Mapped[int] = mapped_column(Integer, ForeignKey("residents.id"), index=True)
    record_id: Mapped[int] = mapped_column(Integer, ForeignKey("nursing_records.id"), index=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="normal")  # normal/low/medium/high
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion_json: Mapped[list] = mapped_column(JSON, default=list)
    requires_handover: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/confirmed/ignored
    ai_raw_json: Mapped[dict] = mapped_column(JSON, default=dict)

    record: Mapped[NursingRecord] = relationship(back_populates="abnormal_events")


class ShiftReport(Base, TimestampMixin):
    __tablename__ = "shift_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    institution_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    shift_name: Mapped[str] = mapped_column(String(80), default="本班次")
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    generated_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    confirmed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


class FamilyReport(Base, TimestampMixin):
    __tablename__ = "family_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resident_id: Mapped[int] = mapped_column(Integer, ForeignKey("residents.id"), index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    visible_to_family: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    confirmed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    target_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
