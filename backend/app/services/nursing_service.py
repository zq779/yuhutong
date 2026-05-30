from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models import (
    AbnormalEvent,
    AuditLog,
    NursingRecord,
    Resident,
    ResidentProfile,
    StructuredRecord,
    User,
)
from app.services.ai_provider import ai_provider


def resident_to_context(resident: Resident) -> dict[str, Any]:
    return {
        "id": resident.id,
        "name": resident.name,
        "age": resident.age,
        "gender": resident.gender,
        "room_no": resident.room_no,
        "care_level": resident.care_level,
        "diseases": resident.diseases or [],
        "allergy_history": resident.allergy_history or [],
        "risk_tags": resident.profile.risk_tags if resident.profile else [],
        "profile_summary": resident.profile.summary if resident.profile else None,
    }


def compute_personal_baseline(db: Session, resident_id: int, days: int = 30, exclude_record_id: int | None = None) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    query = (
        db.query(StructuredRecord)
        .join(NursingRecord, NursingRecord.id == StructuredRecord.record_id)
        .filter(StructuredRecord.resident_id == resident_id)
        .filter(NursingRecord.record_time >= since)
    )
    if exclude_record_id:
        query = query.filter(StructuredRecord.record_id != exclude_record_id)
    rows = query.all()

    def avg(field: str):
        values = [getattr(row, field) for row in rows if getattr(row, field) is not None]
        return round(mean(values), 2) if values else None

    symptom_frequency: dict[str, int] = {}
    for row in rows:
        for symptom in row.symptoms or []:
            symptom_frequency[symptom] = symptom_frequency.get(symptom, 0) + 1

    return {
        "window_days": days,
        "sample_count": len(rows),
        "temperature_avg": avg("temperature"),
        "systolic_bp_avg": avg("systolic_bp"),
        "diastolic_bp_avg": avg("diastolic_bp"),
        "heart_rate_avg": avg("heart_rate"),
        "blood_glucose_avg": avg("blood_glucose"),
        "symptom_frequency": symptom_frequency,
    }


def get_recent_notes(db: Session, resident_id: int, limit: int = 8) -> list[dict[str, Any]]:
    rows = (
        db.query(NursingRecord)
        .options(joinedload(NursingRecord.structured))
        .filter(NursingRecord.resident_id == resident_id)
        .order_by(NursingRecord.record_time.desc())
        .limit(limit)
        .all()
    )
    result = []
    for row in rows:
        item = {
            "time": row.record_time.isoformat() if row.record_time else None,
            "raw_text": row.raw_text,
        }
        if row.structured:
            item["structured"] = {
                "temperature": row.structured.temperature,
                "blood_pressure": [row.structured.systolic_bp, row.structured.diastolic_bp],
                "heart_rate": row.structured.heart_rate,
                "blood_glucose": row.structured.blood_glucose,
                "meal_status": row.structured.meal_status,
                "sleep_status": row.structured.sleep_status,
                "emotion_status": row.structured.emotion_status,
                "symptoms": row.structured.symptoms,
                "action_taken": row.structured.action_taken,
            }
        result.append(item)
    return result


def apply_safety_guardrail(ai_assessment: dict[str, Any], extracted: dict[str, Any]) -> dict[str, Any]:
    """护理场景必要的安全兜底线。"""
    high_words = {"胸痛", "胸闷", "呼吸困难", "摔倒", "跌倒", "意识不清", "昏迷", "抽搐", "呕血"}
    symptoms = set(extracted.get("symptoms") or []) | set(extracted.get("risk_keywords") or [])
    current_level = ai_assessment.get("risk_level", "normal")
    level_order = {"normal": 0, "low": 1, "medium": 2, "high": 3}

    reasons_to_add = []
    suggestions_to_add = []
    minimum = current_level

    if symptoms & high_words:
        minimum = "high"
        reasons_to_add.append("记录中出现胸闷、胸痛、呼吸困难或意识变化等不适表现，需要列为本班重点交接事项。")
        suggestions_to_add.append("请下一班继续观察不适是否缓解，并记录是否伴有头晕、气促、出汗等情况；如症状持续或加重，及时联系值班医生。")

    sys_bp = extracted.get("systolic_bp")
    dia_bp = extracted.get("diastolic_bp")
    if (sys_bp is not None and sys_bp >= 180) or (dia_bp is not None and dia_bp >= 110):
        minimum = "high"
        reasons_to_add.append("本次血压数值明显偏高，需要及时复测并交班说明。")
        suggestions_to_add.append("建议安静休息后复测血压，记录复测时间和数值，并按院内流程联系值班医生。")

    temp = extracted.get("temperature")
    if temp is not None and temp >= 38.5 and level_order.get(minimum, 0) < 2:
        minimum = "medium"
        reasons_to_add.append("本次体温偏高，需要继续观察。")
        suggestions_to_add.append("建议复测体温，观察是否伴有咳嗽、乏力、寒战等情况，并在交班时说明。")

    if level_order.get(minimum, 0) > level_order.get(current_level, 0):
        ai_assessment["risk_level"] = minimum
        ai_assessment["requires_handover"] = True
        ai_assessment["need_human_review"] = True
        ai_assessment["reason"] = (ai_assessment.get("reason") or "") + " " + " ".join(reasons_to_add)
        suggestions = ai_assessment.get("suggestions") or []
        ai_assessment["suggestions"] = suggestions + [s for s in suggestions_to_add if s not in suggestions]
    return ai_assessment


def clean_nursing_language(text: str) -> str:
    if not text:
        return text

    replacements = {
        "AI置信度高": "",
        "AI置信度": "",
        "AI": "系统",
        "大模型": "系统",
        "模型": "系统",
        "算法": "系统",
        "约束规则": "护理要求",
        "medium": "重点观察",
        "high": "重点关注",
        "low": "一般观察",
        "normal": "常规观察",
        "基线": "平时情况",
        "趋势判断": "连续观察",
        "急性心血管事件风险": "胸闷等不适变化",
        "潜在心源性或高血压急症风险": "血压偏高并伴不适",
        "心源性或高血压急症风险": "血压偏高并伴不适",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    banned = [
        "结合年龄及症状组合，",
        "结合年龄及症状组合",
        "加重不确定性",
        "符合护理要求",
        "护理要求中",
        "系统置信度",
    ]
    for item in banned:
        text = text.replace(item, "")

    return " ".join(text.split())


def create_record_with_ai(
    db: Session,
    *,
    resident: Resident,
    nurse: User,
    raw_text: str,
    source: str = "text",
    audio_path: str | None = None,
    record_time: datetime | None = None,
    confirm_after_ai: bool = False,
) -> tuple[NursingRecord, StructuredRecord, AbnormalEvent]:
    # 先完成文本整理，再写入数据库，避免网络失败时SQLite事务长时间占用写锁。
    try:
        context = resident_to_context(resident)
        baseline = compute_personal_baseline(db, resident.id)
        recent_notes = get_recent_notes(db, resident.id)

        extracted = ai_provider.extract_nursing_record(raw_text, context)
        assessment = ai_provider.assess_risk(extracted, context, baseline, recent_notes)
        assessment = apply_safety_guardrail(assessment, extracted)
        assessment["reason"] = clean_nursing_language(assessment.get("reason", ""))
        assessment["suggestions"] = [
            clean_nursing_language(item)
            for item in (assessment.get("suggestions") or [])
        ]

        record = NursingRecord(
            resident_id=resident.id,
            nurse_id=nurse.id,
            raw_text=raw_text,
            audio_path=audio_path,
            source=source,
            record_time=record_time or datetime.now(timezone.utc),
            confirmed=confirm_after_ai,
        )
        db.add(record)
        db.flush()

        structured = StructuredRecord(
            record_id=record.id,
            resident_id=resident.id,
            temperature=extracted.get("temperature"),
            systolic_bp=extracted.get("systolic_bp"),
            diastolic_bp=extracted.get("diastolic_bp"),
            heart_rate=extracted.get("heart_rate"),
            blood_glucose=extracted.get("blood_glucose"),
            meal_status=extracted.get("meal_status"),
            sleep_status=extracted.get("sleep_status"),
            emotion_status=extracted.get("emotion_status"),
            symptoms=extracted.get("symptoms") or [],
            action_taken=extracted.get("action_taken") or [],
            risk_keywords=extracted.get("risk_keywords") or [],
            original_time_text=extracted.get("original_time_text"),
            ai_confidence=float(extracted.get("ai_confidence") or 0),
            ai_raw_json=extracted,
        )
        db.add(structured)
        db.flush()

        abnormal_event = AbnormalEvent(
            resident_id=resident.id,
            record_id=record.id,
            risk_level=assessment.get("risk_level", "normal"),
            reason=assessment.get("reason", "未返回明确原因"),
            suggestion_json=assessment.get("suggestions") or [],
            requires_handover=bool(assessment.get("requires_handover")),
            status="pending" if assessment.get("risk_level") != "normal" else "confirmed",
            ai_raw_json=assessment,
        )
        db.add(abnormal_event)
        db.add(
            AuditLog(
                user_id=nurse.id,
                action="create_nursing_record_with_ai",
                target_type="nursing_record",
                target_id=record.id,
                detail={"resident_id": resident.id, "source": source},
            )
        )

        profile = resident.profile
        if profile is None:
            profile = ResidentProfile(resident_id=resident.id, baseline_json={}, risk_tags=[], summary=None)
            db.add(profile)
        profile.baseline_json = compute_personal_baseline(db, resident.id)

        db.commit()
        db.refresh(record)
        db.refresh(structured)
        db.refresh(abnormal_event)
        return record, structured, abnormal_event
    except Exception:
        db.rollback()
        raise
