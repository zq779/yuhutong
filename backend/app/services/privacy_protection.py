import copy
import math
import random
import re
from typing import Any

from app.core.config import settings


class PersonalizedLocalDP:
    """个性化本地差分隐私保护模块。

    本模块在数据离开本系统、发送到外部文本整理服务前执行：
    1. 对姓名、床位、电话等直接标识做本地替换；
    2. 对体征数值和历史均值加入拉普拉斯噪声；
    3. 对症状、疾病标签等类别信息做泛化处理；
    4. 根据字段敏感程度使用不同隐私预算。

    系统仍在本地数据库中保存护理人员录入的原始记录，用于院内追溯；
    出站到第三方服务的上下文使用保护后的副本。
    """

    disease_groups = {
        "高血压": "心血管相关",
        "冠心病": "心血管相关",
        "高脂血症": "心血管相关",
        "糖尿病": "代谢相关",
        "慢阻肺": "呼吸相关",
        "哮喘": "呼吸相关",
        "帕金森": "神经系统相关",
        "帕金森病": "神经系统相关",
        "骨关节炎": "活动能力相关",
    }

    symptom_groups = {
        "胸闷": "胸部不适",
        "胸痛": "胸部不适",
        "呼吸困难": "呼吸不适",
        "气促": "呼吸不适",
        "头晕": "一般不适",
        "乏力": "一般不适",
        "口干": "饮水与排尿观察",
        "尿少": "饮水与排尿观察",
        "恶心": "消化不适",
        "腹泻": "消化不适",
        "咳嗽": "呼吸不适",
        "发热": "体温观察",
        "摔倒": "安全事件",
        "跌倒": "安全事件",
        "意识不清": "意识状态变化",
    }

    numeric_sensitivity = {
        "temperature": 0.3,
        "systolic_bp": 8.0,
        "diastolic_bp": 5.0,
        "heart_rate": 5.0,
        "blood_glucose": 0.6,
        "temperature_avg": 0.3,
        "systolic_bp_avg": 8.0,
        "diastolic_bp_avg": 5.0,
        "heart_rate_avg": 5.0,
        "blood_glucose_avg": 0.6,
    }

    def enabled(self) -> bool:
        return bool(settings.personalized_ldp_enabled)

    def epsilon_profile(self, resident_context: dict[str, Any] | None = None) -> dict[str, float]:
        resident_context = resident_context or {}
        risk_tags = resident_context.get("risk_tags") or []
        diseases = resident_context.get("diseases") or []
        sensitive_factor = 1.0
        if risk_tags or diseases:
            sensitive_factor = 0.85
        if len(diseases) >= 2 or len(risk_tags) >= 2:
            sensitive_factor = 0.75
        return {
            "identifier": max(0.2, settings.ldp_epsilon_identifier * sensitive_factor),
            "health_tag": max(0.2, settings.ldp_epsilon_health_tag * sensitive_factor),
            "vital": max(0.3, settings.ldp_epsilon_vital * sensitive_factor),
            "text": max(0.3, settings.ldp_epsilon_text * sensitive_factor),
            "report": max(0.3, settings.ldp_epsilon_report * sensitive_factor),
        }

    @staticmethod
    def _laplace(scale: float) -> float:
        if scale <= 0:
            return 0.0
        # random.expovariate生成指数分布，随机符号组合为拉普拉斯噪声。
        sign = -1 if random.random() < 0.5 else 1
        return sign * random.expovariate(1.0 / scale)

    def _noise(self, value: Any, field: str, epsilon: float) -> Any:
        if value is None or not self.enabled():
            return value
        try:
            value_float = float(value)
        except Exception:
            return value
        sensitivity = self.numeric_sensitivity.get(field, 1.0)
        scale = sensitivity / max(epsilon, 1e-6)
        noisy = value_float + self._laplace(scale)

        if "temperature" in field:
            return round(min(max(noisy, 34.0), 42.0), 1)
        if "glucose" in field:
            return round(min(max(noisy, 2.0), 30.0), 1)
        if "bp" in field or field in {"systolic_bp", "diastolic_bp", "heart_rate", "heart_rate_avg"}:
            return int(round(min(max(noisy, 30), 240)))
        return round(noisy, 2)

    @staticmethod
    def _label_for_resident(resident_context: dict[str, Any]) -> str:
        rid = resident_context.get("id") or "X"
        return f"长者{rid}"

    def _generalize_diseases(self, diseases: list[Any], epsilon: float) -> list[str]:
        if not diseases:
            return []
        result = []
        for item in diseases:
            text = str(item)
            generalized = self.disease_groups.get(text)
            if generalized:
                result.append(generalized)
            elif random.random() < min(0.95, math.exp(epsilon) / (math.exp(epsilon) + 1)):
                result.append("其他慢性病相关")
        return sorted(set(result))

    def _generalize_symptoms(self, symptoms: list[Any], epsilon: float) -> list[str]:
        if not symptoms:
            return []
        keep_p = math.exp(epsilon) / (math.exp(epsilon) + 1)
        result = []
        for item in symptoms:
            text = str(item)
            generalized = self.symptom_groups.get(text, text)
            if random.random() < keep_p:
                result.append(generalized)
        return sorted(set(result or [self.symptom_groups.get(str(symptoms[0]), str(symptoms[0]))]))

    def sanitize_resident_context(self, resident_context: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
        if not self.enabled():
            return resident_context, {}
        eps = self.epsilon_profile(resident_context)
        label = self._label_for_resident(resident_context)
        name = resident_context.get("name") or ""
        mapping = {label: name} if name else {}
        age = resident_context.get("age")
        age_group = None
        if isinstance(age, int):
            age_group = f"{age // 10 * 10}岁以上"
        safe = {
            "id": resident_context.get("id"),
            "display_label": label,
            "age_group": age_group,
            "gender": resident_context.get("gender"),
            "room_no": "床位已隐藏",
            "care_level": resident_context.get("care_level"),
            "disease_groups": self._generalize_diseases(resident_context.get("diseases") or [], eps["health_tag"]),
            "allergy_count": len(resident_context.get("allergy_history") or []),
            "risk_tag_count": len(resident_context.get("risk_tags") or []),
            "profile_summary": "已按试用隐私设置隐藏详细描述",
        }
        return safe, mapping

    def sanitize_text(self, text: str, resident_context: dict[str, Any] | None = None) -> str:
        if not text or not self.enabled():
            return text or ""
        resident_context = resident_context or {}
        label = self._label_for_resident(resident_context)
        safe = str(text)
        name = resident_context.get("name")
        if name:
            safe = safe.replace(str(name), label)
        room_no = resident_context.get("room_no")
        if room_no:
            safe = safe.replace(str(room_no), "床位已隐藏")

        # 常见直接标识替换。
        safe = re.sub(r"1[3-9]\d{9}", "联系电话已隐藏", safe)
        safe = re.sub(r"\d{17}[\dXx]", "证件号已隐藏", safe)
        safe = re.sub(r"\d+室[-\d]*|\d+床", "床位已隐藏", safe)

        # 对血压和常见体征数值做本地扰动后再发往外部服务。
        eps = self.epsilon_profile(resident_context)
        vital_eps = eps["vital"]

        def bp_repl(match: re.Match) -> str:
            sys = self._noise(int(match.group(1)), "systolic_bp", vital_eps)
            dia = self._noise(int(match.group(2)), "diastolic_bp", vital_eps)
            return f"{sys}/{dia}"

        safe = re.sub(r"(\d{2,3})\s*/\s*(\d{2,3})", bp_repl, safe)

        def single_repl(field: str, unit: str = ""):
            def repl(match: re.Match) -> str:
                label_text = match.group(1)
                val = float(match.group(2))
                noisy = self._noise(val, field, vital_eps)
                return f"{label_text}{noisy}{unit}"
            return repl

        safe = re.sub(r"(体温\s*)(\d{2}(?:\.\d)?)\s*℃?", single_repl("temperature", "℃"), safe)
        safe = re.sub(r"((?:心率|脉搏)\s*)(\d{2,3})", single_repl("heart_rate"), safe)
        safe = re.sub(r"(血糖\s*)(\d{1,2}(?:\.\d)?)", single_repl("blood_glucose"), safe)
        return safe

    def protect_extraction_input(self, raw_text: str, resident_context: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled():
            return {
                "resident_context": resident_context,
                "raw_nursing_text": raw_text,
                "privacy_metadata": {"enabled": False},
            }
        safe_context, mapping = self.sanitize_resident_context(resident_context)
        safe_text = self.sanitize_text(raw_text, resident_context)
        return {
            "resident_context": safe_context,
            "raw_nursing_text": safe_text,
            "pseudonym_map": mapping,
            "privacy_metadata": {
                "enabled": True,
                "method": "personalized_local_differential_privacy",
                "epsilon_profile": self.epsilon_profile(resident_context),
                "scope": "external_text_processing_payload",
            },
        }

    def protect_structured_record(self, data: dict[str, Any], resident_context: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled():
            return copy.deepcopy(data)
        eps = self.epsilon_profile(resident_context)
        vital_eps = eps["vital"]
        out = copy.deepcopy(data)
        for field in ["temperature", "systolic_bp", "diastolic_bp", "heart_rate", "blood_glucose"]:
            if field in out:
                out[field] = self._noise(out.get(field), field, vital_eps)
        if isinstance(out.get("blood_pressure"), list) and len(out["blood_pressure"]) >= 2:
            out["blood_pressure"] = [
                self._noise(out["blood_pressure"][0], "systolic_bp", vital_eps),
                self._noise(out["blood_pressure"][1], "diastolic_bp", vital_eps),
            ]
        for field in ["symptoms", "risk_keywords"]:
            out[field] = self._generalize_symptoms(out.get(field) or [], eps["health_tag"])
        return out

    def protect_baseline(self, baseline: dict[str, Any], resident_context: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled():
            return copy.deepcopy(baseline)
        eps = self.epsilon_profile(resident_context)
        out = copy.deepcopy(baseline)
        for field in ["temperature_avg", "systolic_bp_avg", "diastolic_bp_avg", "heart_rate_avg", "blood_glucose_avg"]:
            out[field] = self._noise(out.get(field), field, eps["vital"])
        if "symptom_frequency" in out:
            out["symptom_frequency"] = {self.symptom_groups.get(str(k), str(k)): "已计入" for k in out.get("symptom_frequency", {})}
        return out

    def protect_recent_notes(self, notes: list[dict[str, Any]], resident_context: dict[str, Any]) -> list[dict[str, Any]]:
        if not self.enabled():
            return copy.deepcopy(notes)
        safe_notes = []
        for item in notes[:5]:
            row = {
                "time": item.get("time"),
                "raw_text": self.sanitize_text(item.get("raw_text") or "", resident_context),
            }
            if item.get("structured"):
                row["structured"] = self.protect_structured_record(item["structured"], resident_context)
            safe_notes.append(row)
        return safe_notes

    def protect_assessment_inputs(
        self,
        extracted: dict[str, Any],
        resident_context: dict[str, Any],
        baseline: dict[str, Any],
        recent_notes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        safe_context, mapping = self.sanitize_resident_context(resident_context)
        return {
            "resident_context": safe_context,
            "latest_nursing_record": self.protect_structured_record(extracted, resident_context),
            "usual_status_reference": self.protect_baseline(baseline, resident_context),
            "recent_nursing_notes": self.protect_recent_notes(recent_notes, resident_context),
            "pseudonym_map": mapping,
            "privacy_metadata": {
                "enabled": self.enabled(),
                "method": "personalized_local_differential_privacy",
                "epsilon_profile": self.epsilon_profile(resident_context),
                "scope": "external_risk_assessment_payload",
            },
        }

    def protect_report_payload(self, payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
        if not self.enabled():
            return copy.deepcopy(payload), {}
        payload = copy.deepcopy(payload)
        reverse: dict[str, str] = {}

        def protect_row(row: dict[str, Any]) -> dict[str, Any]:
            rid = row.get("resident_id") or row.get("event_id") or "X"
            name = row.get("resident_name")
            label = f"长者{rid}"
            if name:
                reverse[label] = str(name)
                row["resident_name"] = label
            context = {"id": rid, "name": name}
            if row.get("raw_text"):
                row["raw_text"] = self.sanitize_text(row["raw_text"], context)
            if row.get("structured"):
                row["structured"] = self.protect_structured_record(row["structured"], context)
            if row.get("reason"):
                row["reason"] = self.sanitize_text(row["reason"], context)
            return row

        if "records" in payload:
            payload["records"] = [protect_row(row) for row in payload.get("records") or []]
        if "abnormal_events" in payload:
            payload["abnormal_events"] = [protect_row(row) for row in payload.get("abnormal_events") or []]
        if "resident" in payload:
            resident = payload["resident"] or {}
            name = resident.get("name")
            rid = resident.get("id") or resident.get("room_no") or "F"
            label = f"长者{rid}"
            if name:
                reverse[label] = str(name)
            resident["name"] = label
            resident["room_no"] = "床位已隐藏"
            payload["resident"] = resident
        payload["privacy_metadata"] = {
            "enabled": True,
            "method": "personalized_local_differential_privacy",
            "epsilon_profile": {
                "report": settings.ldp_epsilon_report,
                "text": settings.ldp_epsilon_text,
                "vital": settings.ldp_epsilon_vital,
            },
            "scope": "external_report_payload",
        }
        return payload, reverse

    @staticmethod
    def restore_pseudonyms(text: str, mapping: dict[str, str]) -> str:
        if not text:
            return text
        restored = text
        for label, name in mapping.items():
            if name:
                restored = restored.replace(label, name)
        return restored

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled(),
            "method": "个性化本地差分隐私",
            "scope": "外部文本整理请求前的本地扰动与脱敏",
            "epsilon_profile": {
                "identifier": settings.ldp_epsilon_identifier,
                "health_tag": settings.ldp_epsilon_health_tag,
                "vital": settings.ldp_epsilon_vital,
                "text": settings.ldp_epsilon_text,
                "report": settings.ldp_epsilon_report,
            },
        }


privacy_protector = PersonalizedLocalDP()
