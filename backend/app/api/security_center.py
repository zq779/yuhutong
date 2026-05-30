import shutil
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.db.session import get_db
from app.models import (
    AbnormalEvent,
    AuditLog,
    FamilyReport,
    NursingRecord,
    ShiftReport,
    StructuredRecord,
    User,
)
from app.services.audit_service import write_audit_log
from app.services.privacy_protection import privacy_protector

router = APIRouter(prefix="/security", tags=["security"] )


@router.get("/status")
def security_status(current_user: User = Depends(require_roles("admin", "nurse"))):
    return {
        "privacy_trial_mode": settings.privacy_trial_mode,
        "family_raw_records_enabled": settings.allow_family_raw_records,
        "max_audio_upload_mb": settings.max_audio_upload_mb,
        "data_retention_days": settings.data_retention_days,
        "upload_dir": settings.upload_dir,
        "sensitive_files_excluded": ["backend/.env", "*.db", "backend/app/uploads/*", ".venv/"],
        "family_access_scope": "绑定老人且仅限已确认日报",
        "record_confirmation": "护理记录、交接文档和家属同步内容均保留确认状态",
        "personalized_ldp": privacy_protector.status(),
    }


@router.get("/protocol")
def protocol(current_user: User = Depends(require_roles("admin", "nurse"))):
    return {
        "title": "数据安全与隐私保护协议",
        "items": [
            "系统仅用于护理记录整理、班次交接辅助和家属信息同步，不作为医疗诊断依据。",
            "试用阶段优先使用脱敏编号，不采集身份证号、家庭住址、银行卡号等非必要信息。",
            "家属账号只能查看绑定老人且已确认的同步内容。",
            "语音文件仅用于护理记录转写，试用结束后可删除。",
            "正式部署应通过HTTPS访问，后端服务不直接暴露到公网。",
            "环境变量、数据库、上传文件和运行日志不得提交到公开仓库。",
            "导出试用材料前应对老人姓名、床位、联系方式和健康细节进行脱敏。",
            "系统启用个性化本地差分隐私保护：在数据发送到外部文本整理服务前，先在本地完成身份替换、类别泛化和体征数值扰动。",
            "不同字段使用不同保护强度：身份标识和疾病标签保护更强，体征数值在可用范围内加入拉普拉斯噪声，交接文档在出站前使用临时编号替代真实姓名。",
            "本地数据库仍保留护理人员确认后的原始记录，便于院内追溯；对外服务只接收保护后的副本。",
        ],
    }


@router.get("/privacy-budget")
def privacy_budget(current_user: User = Depends(require_roles("admin", "nurse"))):
    return privacy_protector.status()


@router.post("/trial/clear")
def clear_trial_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    # 仅清理试用业务数据，不删除账号和老人基础信息。
    db.query(StructuredRecord).delete()
    db.query(AbnormalEvent).delete()
    db.query(FamilyReport).delete()
    db.query(ShiftReport).delete()
    db.query(NursingRecord).delete()
    db.query(AuditLog).delete()

    upload_dir = Path(settings.upload_dir)
    if upload_dir.exists():
        for item in upload_dir.iterdir():
            if item.name == ".gitkeep":
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink(missing_ok=True)

    write_audit_log(db, current_user, "clear_trial_data", "trial_data", None, {"scope": "records_reports_uploads"})
    db.commit()
    return {"message": "试用数据已清理，账号和老人基础信息已保留。"}
