from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models import (
    AbnormalEvent,
    FamilyReport,
    NursingRecord,
    Resident,
    ResidentProfile,
    ShiftReport,
    StructuredRecord,
    User,
)


def seed_demo_data(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    nurse = User(
        username="nurse",
        password_hash=get_password_hash("123456"),
        full_name="王护工",
        role="nurse",
        institution_id=1,
    )
    admin = User(
        username="admin",
        password_hash=get_password_hash("123456"),
        full_name="院方管理员",
        role="admin",
        institution_id=1,
    )
    family_zhang = User(
        username="family_zhang",
        password_hash=get_password_hash("123456"),
        full_name="张桂芳家属",
        role="family",
        institution_id=1,
    )
    family_li = User(
        username="family_li",
        password_hash=get_password_hash("123456"),
        full_name="李建国家属",
        role="family",
        institution_id=1,
    )
    db.add_all([nurse, admin, family_zhang, family_li])
    db.flush()

    residents = [
        Resident(
            name="张桂芳",
            age=78,
            gender="女",
            room_no="302室",
            diseases=["冠心病", "高血压"],
            allergy_history=["青霉素"],
            family_user_id=family_zhang.id,
            care_level="一级护理",
            note="夜间需重点巡视，关注血压波动与食欲变化。",
        ),
        Resident(
            name="李建国",
            age=81,
            gender="男",
            room_no="305室",
            diseases=["慢阻肺", "高脂血症"],
            allergy_history=[],
            family_user_id=family_li.id,
            care_level="二级护理",
            note="关注呼吸道症状，天气变化时注意保暖。",
        ),
        Resident(
            name="王淑芬",
            age=78,
            gender="女",
            room_no="302室-2",
            diseases=["高血压", "糖尿病"],
            allergy_history=[],
            family_user_id=None,
            care_level="一级护理",
            note="餐后需关注血糖，家属较关注日常状态。",
        ),
        Resident(
            name="陈志远",
            age=76,
            gender="男",
            room_no="206室",
            diseases=["帕金森病"],
            allergy_history=[],
            family_user_id=None,
            care_level="二级护理",
            note="起身慢，需注意行走安全。",
        ),
        Resident(
            name="吴秀英",
            age=84,
            gender="女",
            room_no="101室",
            diseases=["骨关节炎"],
            allergy_history=[],
            family_user_id=None,
            care_level="三级护理",
            note="日常疼痛评分需登记，鼓励适度活动。",
        ),
    ]
    db.add_all(residents)
    db.flush()

    profiles = [
        ResidentProfile(
            resident_id=residents[0].id,
            baseline_json={
                "systolic_bp_avg": 132,
                "diastolic_bp_avg": 82,
                "heart_rate_avg": 80,
                "temperature_avg": 36.5,
                "blood_glucose_avg": 7.8,
                "sample_count": 12,
            },
            risk_tags=["血压波动", "食欲观察", "夜间巡视"],
            summary="平日血压控制在130/80左右，近期偶有食欲下降。",
        ),
        ResidentProfile(
            resident_id=residents[1].id,
            baseline_json={"oxygen_avg": 96, "temperature_avg": 36.4, "sample_count": 8},
            risk_tags=["呼吸观察"],
            summary="日常血氧基本稳定，换季时易咳嗽。",
        ),
        ResidentProfile(
            resident_id=residents[2].id,
            baseline_json={"systolic_bp_avg": 145, "diastolic_bp_avg": 88, "blood_glucose_avg": 8.5, "sample_count": 10},
            risk_tags=["血糖波动", "餐后复测"],
            summary="需留意空腹与餐后血糖变化。",
        ),
        ResidentProfile(
            resident_id=residents[3].id,
            baseline_json={"heart_rate_avg": 74, "sample_count": 5},
            risk_tags=["步态观察"],
            summary="行动较慢，建议起居时协助。",
        ),
        ResidentProfile(
            resident_id=residents[4].id,
            baseline_json={"temperature_avg": 36.3, "sample_count": 5},
            risk_tags=["疼痛评分"],
            summary="关注天气变化引起的关节不适。",
        ),
    ]
    db.add_all(profiles)
    db.flush()

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    demo_rows = [
        {
            "resident": residents[0],
            "time": now - timedelta(hours=7),
            "raw_text": "晨起诉头晕、口干，自行洗漱较慢。测体温36.2℃，血压148/92mmHg，血氧96%，空腹血糖8.6mmol/L。",
            "structured": {
                "temperature": 36.2,
                "systolic_bp": 148,
                "diastolic_bp": 92,
                "heart_rate": 86,
                "blood_glucose": 8.6,
                "meal_status": "早餐前",
                "sleep_status": "夜间醒2次",
                "emotion_status": "一般",
                "symptoms": ["头晕", "口干"],
                "action_taken": ["已记录晨起情况", "已提醒慢起身"],
                "risk_keywords": ["血压偏高", "空腹血糖偏高"],
            },
        },
        {
            "resident": residents[0],
            "time": now - timedelta(hours=5, minutes=30),
            "raw_text": "早餐进食燕麦粥半碗，鸡蛋清1个，服用硝苯地平30mg、二甲双胍0.5g、阿司匹林100mg。早餐后仍诉食欲一般。",
            "structured": {
                "meal_status": "早餐五成",
                "emotion_status": "平稳",
                "symptoms": ["食欲一般"],
                "action_taken": ["已协助服药", "已记录进食量"],
                "risk_keywords": ["进食偏少"],
            },
        },
        {
            "resident": residents[0],
            "time": now - timedelta(hours=3, minutes=40),
            "raw_text": "午间复查，患者说恶心较晨起减轻，坐位休息后可交流。午休前表示近三天夜间入睡困难，自述一夜醒四次。",
            "structured": {
                "sleep_status": "近三天入睡困难",
                "emotion_status": "可交流",
                "symptoms": ["恶心", "睡眠欠佳"],
                "action_taken": ["已记录睡眠情况"],
                "risk_keywords": ["睡眠欠佳"],
            },
        },
        {
            "resident": residents[0],
            "time": now - timedelta(hours=2, minutes=10),
            "raw_text": "中午喝了半碗粥，说有点犯困不想下床。刚测体温36.4℃，血压138/86mmHg，血氧97%，暂无胸闷胸痛。嘴巴仍偏干，小便比平时少。",
            "structured": {
                "temperature": 36.4,
                "systolic_bp": 138,
                "diastolic_bp": 86,
                "heart_rate": 82,
                "meal_status": "午餐半碗粥",
                "emotion_status": "平稳",
                "symptoms": ["乏困", "口干", "尿少"],
                "action_taken": ["已提醒补充温水", "已安排床边休息"],
                "risk_keywords": ["饮水不足", "排尿观察"],
            },
        },
        {
            "resident": residents[0],
            "time": now - timedelta(minutes=50),
            "raw_text": "下午复测血压150/95mmHg，心率88次/分。情绪稳定，配合测量，已联系值班医生并继续观察。",
            "structured": {
                "systolic_bp": 150,
                "diastolic_bp": 95,
                "heart_rate": 88,
                "emotion_status": "稳定",
                "symptoms": [],
                "action_taken": ["已联系值班医生", "已加强血压监测"],
                "risk_keywords": ["血压升高"],
            },
        },
        {
            "resident": residents[1],
            "time": now - timedelta(hours=4),
            "raw_text": "上午精神尚可，血氧96%，轻咳两次，无明显气促。",
            "structured": {
                "temperature": 36.5,
                "heart_rate": 76,
                "emotion_status": "尚可",
                "symptoms": ["轻咳"],
                "action_taken": ["已提醒多饮温水"],
                "risk_keywords": [],
            },
        },
        {
            "resident": residents[2],
            "time": now - timedelta(hours=1, minutes=35),
            "raw_text": "午餐后血糖9.1mmol/L，血压145/88mmHg，午睡后精神较好。",
            "structured": {
                "systolic_bp": 145,
                "diastolic_bp": 88,
                "blood_glucose": 9.1,
                "emotion_status": "较好",
                "meal_status": "午餐七成",
                "symptoms": [],
                "action_taken": ["已提醒控制甜食"],
                "risk_keywords": ["餐后血糖偏高"],
            },
        },
    ]

    created_records = []
    for row in demo_rows:
        rec = NursingRecord(
            resident_id=row["resident"].id,
            nurse_id=nurse.id,
            raw_text=row["raw_text"],
            source="seed",
            record_time=row["time"],
            confirmed=True,
        )
        db.add(rec)
        db.flush()
        s = row["structured"]
        db.add(
            StructuredRecord(
                record_id=rec.id,
                resident_id=row["resident"].id,
                temperature=s.get("temperature"),
                systolic_bp=s.get("systolic_bp"),
                diastolic_bp=s.get("diastolic_bp"),
                heart_rate=s.get("heart_rate"),
                blood_glucose=s.get("blood_glucose"),
                meal_status=s.get("meal_status"),
                sleep_status=s.get("sleep_status"),
                emotion_status=s.get("emotion_status"),
                symptoms=s.get("symptoms") or [],
                action_taken=s.get("action_taken") or [],
                risk_keywords=s.get("risk_keywords") or [],
                ai_confidence=0.98,
                ai_raw_json={"source": "seed"},
            )
        )
        created_records.append(rec)

    latest_zhang = created_records[4]
    db.add(
        AbnormalEvent(
            resident_id=residents[0].id,
            record_id=latest_zhang.id,
            risk_level="high",
            reason="下午血压升至150/95mmHg，结合既往高血压病史，建议本班次继续复测并交班说明。",
            suggestion_json=[
                "晚间再测1次血压并记录数值变化。",
                "若复测仍偏高，按院内流程再次联系值班医生。",
                "巡视时观察头晕、胸闷、乏力等不适是否加重。",
            ],
            requires_handover=True,
            status="pending",
            ai_raw_json={"source": "seed"},
        )
    )

    db.add(
        FamilyReport(
            resident_id=residents[0].id,
            content=(
                "今天整体精神状态还可以，午后血压较上午略高，护理人员已及时联系值班医生并加强监测。"
                "午餐进食量一般，已提醒少量多次饮水，情绪稳定，请家属放心，我们会继续关注晚间情况。"
            ),
            visible_to_family=True,
            generated_by=nurse.id,
            confirmed_by=nurse.id,
        )
    )

    db.add(
        ShiftReport(
            institution_id=1,
            shift_name="白班交接",
            start_time=now - timedelta(hours=12),
            end_time=now,
            content=(
                "一、重点关注：张桂芳，78岁，既往有冠心病和高血压。下午复测血压150/95mmHg，已联系值班医生，"
                "晚间建议继续监测血压并观察头晕、乏力、口干及排尿情况。\n"
                "二、一般情况：李建国上午血氧稳定，偶有轻咳；王淑芬餐后血糖偏高，已提醒控制甜食。\n"
                "三、接班建议：按计划完成晚间巡视、服药核对和体征复测，重点老人需在交班本上单列说明。"
            ),
            generated_by=nurse.id,
            confirmed_by=nurse.id,
        )
    )

    db.commit()
