from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: str
    institution_id: int


class ResidentCreate(BaseModel):
    name: str
    age: int
    gender: str
    room_no: str
    diseases: list[str] = []
    allergy_history: list[str] = []
    family_user_id: int | None = None
    care_level: str = "二级护理"
    note: str | None = None


class ResidentUpdate(BaseModel):
    name: str | None = None
    age: int | None = None
    gender: str | None = None
    room_no: str | None = None
    diseases: list[str] | None = None
    allergy_history: list[str] | None = None
    family_user_id: int | None = None
    care_level: str | None = None
    note: str | None = None


class ResidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    institution_id: int
    name: str
    age: int
    gender: str
    room_no: str
    diseases: list[str]
    allergy_history: list[str]
    family_user_id: int | None
    care_level: str
    note: str | None


class NursingRecordTextIn(BaseModel):
    resident_id: int
    raw_text: str = Field(min_length=1)
    record_time: datetime | None = None
    confirm_after_ai: bool = False


class StructuredRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    record_id: int
    resident_id: int
    temperature: float | None
    systolic_bp: int | None
    diastolic_bp: int | None
    heart_rate: int | None
    blood_glucose: float | None
    meal_status: str | None
    sleep_status: str | None
    emotion_status: str | None
    symptoms: list[Any]
    action_taken: list[Any]
    risk_keywords: list[Any]
    original_time_text: str | None
    ai_confidence: float
    ai_raw_json: dict[str, Any]


class AbnormalEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resident_id: int
    record_id: int
    risk_level: str
    reason: str
    suggestion_json: list[Any]
    requires_handover: bool
    status: str
    created_at: datetime


class NursingRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resident_id: int
    nurse_id: int
    raw_text: str
    audio_path: str | None
    source: str
    record_time: datetime
    confirmed: bool
    created_at: datetime
    structured: StructuredRecordOut | None = None
    abnormal_events: list[AbnormalEventOut] = []


class RecordProcessOut(BaseModel):
    record: NursingRecordOut
    structured: StructuredRecordOut | None
    abnormal_event: AbnormalEventOut | None


class AbnormalStatusUpdate(BaseModel):
    status: Literal["confirmed", "ignored"]


class ShiftReportGenerateIn(BaseModel):
    shift_name: str = "本班次"
    start_time: datetime | None = None
    end_time: datetime | None = None


class ShiftReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    institution_id: int
    shift_name: str
    start_time: datetime
    end_time: datetime
    content: str
    generated_by: int
    confirmed_by: int | None
    created_at: datetime


class FamilyReportGenerateIn(BaseModel):
    resident_id: int
    visible_to_family: bool = False


class FamilyReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resident_id: int
    content: str
    visible_to_family: bool
    generated_by: int
    confirmed_by: int | None
    created_at: datetime


class DashboardOverview(BaseModel):
    resident_count: int
    today_record_count: int
    pending_abnormal_count: int
    high_risk_count: int
