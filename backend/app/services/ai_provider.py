import json
import os
import re
import shutil
import subprocess
from http import HTTPStatus
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from openai import OpenAI

from app.core.config import settings
from app.services.privacy_protection import privacy_protector


class AIProvider:
    """文本整理与语音转写接入层。"""

    def __init__(self) -> None:
        api_key = settings.effective_llm_api_key
        if not api_key:
            self.client = None
        else:
            kwargs: dict[str, Any] = {"api_key": api_key}
            if settings.effective_llm_base_url:
                kwargs["base_url"] = settings.effective_llm_base_url
            self.client = OpenAI(**kwargs)

    def _require_client(self) -> OpenAI:
        if self.client is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "文本整理服务未配置。请复制.env.example为.env，"
                    "填写服务密钥后重启服务。"
                ),
            )
        return self.client

    @staticmethod
    def _json_loads_strict(content: str) -> dict[str, Any]:
        content = (content or "").strip()
        if content.startswith("```"):
            content = content.strip("`").strip()
            if content.lower().startswith("json"):
                content = content[4:].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"文本整理结果不是合法JSON：{content[:300]}",
            ) from exc


    @staticmethod
    def _number_after(pattern: str, text: str, cast=float):
        match = re.search(pattern, text)
        if not match:
            return None
        try:
            return cast(match.group(1))
        except Exception:
            return None

    def _local_extract_nursing_record(self, raw_text: str) -> dict[str, Any]:
        text = raw_text or ""
        bp = re.search(r"(\d{2,3})\s*/\s*(\d{2,3})", text)
        symptoms = [w for w in ["胸闷", "胸痛", "头晕", "乏力", "口干", "尿少", "咳嗽", "发热", "腹泻", "恶心", "摔倒", "呼吸困难"] if w in text]
        actions = [w for w in ["已联系值班医生", "已通知护士长", "已复测", "已协助服药", "已联系家属", "已提醒饮水", "已安排休息"] if w in text]
        risk_keywords = []
        if bp and (int(bp.group(1)) >= 150 or int(bp.group(2)) >= 95):
            risk_keywords.append("血压升高")
        if any(w in symptoms for w in ["胸闷", "胸痛", "呼吸困难", "摔倒"]):
            risk_keywords.append("重点关注")
        if "半碗" in text or "吃得少" in text or "进食少" in text:
            risk_keywords.append("进食偏少")
        if "尿少" in text or "口干" in text:
            risk_keywords.append("饮水和排尿观察")
        return {
            "original_time_text": None,
            "temperature": self._number_after(r"体温\s*(\d{2}(?:\.\d)?)", text, float),
            "systolic_bp": int(bp.group(1)) if bp else None,
            "diastolic_bp": int(bp.group(2)) if bp else None,
            "heart_rate": self._number_after(r"(?:心率|脉搏)\s*(\d{2,3})", text, int),
            "blood_glucose": self._number_after(r"(?:血糖)\s*(\d{1,2}(?:\.\d)?)", text, float),
            "meal_status": "进食偏少" if ("半碗" in text or "吃得少" in text or "进食少" in text) else None,
            "sleep_status": "睡眠欠佳" if ("睡不" in text or "醒" in text or "失眠" in text) else None,
            "emotion_status": "稳定" if "情绪稳定" in text else None,
            "symptoms": symptoms,
            "action_taken": actions or ["已记录"],
            "risk_keywords": risk_keywords,
            "ai_confidence": 0.70,
            "need_human_review": True,
        }

    def _local_assess_risk(self, extracted: dict[str, Any], resident_context: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
        level = "normal"
        reasons = []
        suggestions = []
        sys_bp = extracted.get("systolic_bp")
        dia_bp = extracted.get("diastolic_bp")
        symptoms = set(extracted.get("symptoms") or []) | set(extracted.get("risk_keywords") or [])
        if symptoms & {"胸闷", "胸痛", "呼吸困难", "摔倒"}:
            level = "high"
            reasons.append("记录中包含需要优先交接的身体不适表现。")
            suggestions.append("请护理人员复核记录，必要时联系值班医生。")
        if (sys_bp and sys_bp >= 150) or (dia_bp and dia_bp >= 95):
            if level != "high":
                level = "medium"
            reasons.append("本次血压较高，需要继续观察变化。")
            suggestions.append("建议晚间复测血压，并在交接时说明。")
        if {"口干", "尿少"} & symptoms:
            if level == "normal":
                level = "low"
            reasons.append("记录中提到口干或排尿减少，需留意饮水和排尿情况。")
            suggestions.append("巡视时继续记录饮水量和排尿情况。")
        if not reasons:
            reasons.append("本次记录未见明显异常，按常规护理继续观察。")
            suggestions.append("按原护理计划进行巡视、体征记录和交接。")
        return {
            "risk_level": level,
            "reason": " ".join(reasons),
            "suggestions": suggestions,
            "requires_handover": level in {"medium", "high"},
            "family_report_allowed": True,
            "need_human_review": True,
        }

    def _local_shift_report(self, payload: dict[str, Any]) -> str:
        records = payload.get("records") or []
        events = payload.get("abnormal_events") or []
        lines = [f"{payload.get('shift_name', '本班次')}护理交接文档", ""]
        if events:
            lines.append("一、重点关注")
            for ev in events:
                lines.append(f"- {ev.get('resident_name') or '未命名老人'}：{ev.get('reason')} 接班建议：{'；'.join(ev.get('suggestions') or [])}")
        else:
            lines.append("一、重点关注：本班次暂无新增重点关注事项。")
        lines.append("\n二、护理记录摘要")
        for row in records[-8:]:
            lines.append(f"- {row.get('resident_name') or '未命名老人'}：{row.get('raw_text')}")
        lines.append("\n三、接班建议：请接班人员核对未完成事项，继续记录体征、进食、精神状态和已处理情况。")
        return "\n".join(lines)

    def _local_family_report(self, payload: dict[str, Any]) -> str:
        resident = payload.get("resident") or {}
        records = payload.get("records") or []
        events = payload.get("abnormal_events") or []
        name = resident.get("name") or "老人"
        latest = records[-1].get("raw_text") if records else "今日暂无新增护理记录。"
        text = f"{name}今日整体情况已由护理人员记录。{latest}"
        if events:
            text += " 护理人员已对需要关注的情况进行记录，并会继续观察。"
        else:
            text += " 当前无新增特殊交接事项。"
        return text

    @staticmethod
    def _audio_format_from_path(path: Path) -> str:
        suffix = path.suffix.lower().lstrip(".")
        mapping = {
            "wav": "wav",
            "mp3": "mp3",
            "aac": "aac",
            "amr": "amr",
            "pcm": "pcm",
            "opus": "opus",
            "ogg": "opus",
            "m4a": "aac",
        }
        return mapping.get(suffix, suffix)

    @staticmethod
    def _convert_to_wav_if_needed(path: Path) -> Path:
        """浏览器常见webm录音需要转换为wav。"""
        suffix = path.suffix.lower()
        if suffix != ".webm":
            return path
        if shutil.which("ffmpeg") is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "当前上传的是webm录音，但系统未安装ffmpeg，无法转换为可识别的wav格式。"
                    "请执行：sudo apt install ffmpeg -y，或上传wav/mp3/m4a文件。"
                ),
            )
        wav_path = path.with_suffix(".wav")
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(settings.dashscope_asr_sample_rate),
            str(wav_path),
        ]
        completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if completed.returncode != 0:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"ffmpeg转换音频失败：{completed.stderr[-500:]}",
            )
        return wav_path

    def transcribe_audio(self, audio_path: str) -> str:
        path = Path(audio_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail="音频文件不存在")

        if settings.ai_provider.lower() != "qwen":
            client = self._require_client()
            with path.open("rb") as audio_file:
                result = client.audio.transcriptions.create(
                    model=settings.openai_asr_model,
                    file=audio_file,
                    language="zh",
                )
            return getattr(result, "text", str(result)).strip()

        api_key = settings.effective_asr_api_key
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="语音转写服务未配置，请填写服务密钥。",
            )

        try:
            import dashscope
            from dashscope.audio.asr import Recognition
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="语音转写依赖未安装。请执行：python -m pip install dashscope",
            ) from exc

        dashscope.api_key = api_key
        prepared_path = self._convert_to_wav_if_needed(path)
        audio_format = self._audio_format_from_path(prepared_path)
        recognition = Recognition(
            model=settings.dashscope_asr_model,
            format=audio_format,
            sample_rate=settings.dashscope_asr_sample_rate,
            language_hints=["zh", "en"],
            callback=None,
        )
        result = recognition.call(str(prepared_path))
        if getattr(result, "status_code", None) != HTTPStatus.OK:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"语音转写失败：{getattr(result, 'message', result)}",
            )
        sentence = result.get_sentence()
        if isinstance(sentence, dict):
            text = sentence.get("text") or sentence.get("sentence") or ""
        else:
            text = str(sentence)
        text = text.strip()
        if not text:
            raise HTTPException(status_code=422, detail="语音识别结果为空，请检查音频是否清晰。")
        return text

    def _chat_json(self, *, messages: list[dict[str, str]], temperature: float) -> dict[str, Any]:
        client = self._require_client()
        completion = client.chat.completions.create(
            model=settings.effective_text_model,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
        )
        content = completion.choices[0].message.content or "{}"
        return self._json_loads_strict(content)

    def extract_nursing_record(self, raw_text: str, resident_context: dict[str, Any]) -> dict[str, Any]:
        expected_keys = [
            "original_time_text",
            "temperature",
            "systolic_bp",
            "diastolic_bp",
            "heart_rate",
            "blood_glucose",
            "meal_status",
            "sleep_status",
            "emotion_status",
            "symptoms",
            "action_taken",
            "risk_keywords",
            "ai_confidence",
            "need_human_review",
        ]
        local_exact = self._local_extract_nursing_record(raw_text)
        if self.client is None:
            return local_exact

        protected = privacy_protector.protect_extraction_input(raw_text, resident_context)

        messages = [
            {
                "role": "system",
                "content": (
                    "你是养老护理文书结构化助手。请只根据输入文本抽取事实字段，"
                    "不要补充文本中没有出现的数据。必须输出合法JSON对象，不要输出Markdown。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "task": "请把护理口述文本抽取为JSON。无法确定的字段填null或空数组。",
                        "required_json_keys": expected_keys,
                        "json_type_rules": {
                            "symptoms": "string array",
                            "action_taken": "string array",
                            "risk_keywords": "string array",
                            "ai_confidence": "0到1之间的小数",
                            "need_human_review": "boolean",
                        },
                        "resident_context": protected["resident_context"],
                        "raw_nursing_text": protected["raw_nursing_text"],
                        "privacy_note": "输入文本已在本地完成脱敏和个性化扰动，请按文本事实整理，不要还原身份信息。",
                        "privacy_metadata": protected.get("privacy_metadata"),
                        "field_rules": {
                            "blood_pressure": "例如150/95表示systolic_bp=150, diastolic_bp=95",
                            "symptoms": "胸闷、胸痛、头晕、摔倒、发热、咳嗽、腹泻等",
                            "action_taken": "已通知护士长、已复测、已协助服药、已联系家属等",
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        data = self._chat_json(messages=messages, temperature=0.1)
        for key in ["symptoms", "action_taken", "risk_keywords"]:
            if data.get(key) is None:
                data[key] = []

        # 外部服务只接收保护后的文本。本地再把关键体征还原为护理员原始记录中的数值，
        # 既保证出站隐私保护，也保证院内护理记录准确可追溯。
        for key in ["temperature", "systolic_bp", "diastolic_bp", "heart_rate", "blood_glucose"]:
            if local_exact.get(key) is not None:
                data[key] = local_exact.get(key)
        if not data.get("symptoms") and local_exact.get("symptoms"):
            data["symptoms"] = local_exact.get("symptoms")
        if not data.get("action_taken") and local_exact.get("action_taken"):
            data["action_taken"] = local_exact.get("action_taken")
        if not data.get("risk_keywords") and local_exact.get("risk_keywords"):
            data["risk_keywords"] = local_exact.get("risk_keywords")

        data["ai_confidence"] = float(data.get("ai_confidence") or 0)
        data["need_human_review"] = bool(data.get("need_human_review", True))
        data["privacy_protection"] = protected.get("privacy_metadata")
        return data

    def assess_risk(
        self,
        extracted: dict[str, Any],
        resident_context: dict[str, Any],
        baseline: dict[str, Any],
        recent_notes: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self.client is None:
            return self._local_assess_risk(extracted, resident_context, baseline)

        protected = privacy_protector.protect_assessment_inputs(extracted, resident_context, baseline, recent_notes)
        latest_record = {k: v for k, v in protected["latest_nursing_record"].items() if k not in {"ai_confidence", "need_human_review"}}
        usual_reference = {k: v for k, v in protected["usual_status_reference"].items() if k not in {"sample_count"}}

        messages = [
            {
                "role": "system",
                "content": (
                    "你是养老院护理交接文书整理员。请根据老人基础信息、近期记录和本次护理记录，"
                    "整理护理人员可直接使用的重点关注内容。语言必须自然、简洁，像养老院交班记录。"
                    "不要写医疗诊断，不要写病名推断，不要写概率、置信度、模型、算法、规则、基线、medium、high等技术词。"
                    "不要出现“AI”“大模型”“智能分析”等表述。"
                    "只使用护理场景用语，例如：重点观察、复测、记录变化、交班说明、联系值班医生。"
                    "输出必须是合法JSON对象，不要输出Markdown。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "task": "根据老人基础信息、近期护理记录和本次护理记录，整理本班次护理关注程度和交接建议，并输出JSON。",
                        "required_json_keys": [
                            "risk_level",
                            "reason",
                            "suggestions",
                            "requires_handover",
                            "family_report_allowed",
                            "need_human_review",
                        ],
                        "risk_level_enum_for_internal_use_only": ["normal", "low", "medium", "high"],
                        "resident_context": protected["resident_context"],
                        "usual_status_reference": usual_reference,
                        "latest_nursing_record": latest_record,
                        "recent_nursing_notes": protected["recent_nursing_notes"],
                        "privacy_note": "发送给你的内容已在本地完成脱敏和个性化扰动，请只整理护理交接事项，不要还原身份信息。",
                        "privacy_metadata": protected.get("privacy_metadata"),
                        "writing_rules": [
                            "reason字段要写成一句护理交班说明，不要像技术分析报告。",
                            "suggestions字段只写具体可执行事项，例如复测血压、观察症状、记录变化、联系值班医生。",
                            "不要出现AI、模型、置信度、约束规则、medium、high、基线、趋势判断等词。",
                            "不要写诊断结论，不要夸大风险。",
                            "如出现胸闷、胸痛、呼吸困难、摔倒、意识不清等情况，应列为重点交接事项。"
                        ],
                        "output_example": {
                            "risk_level": "high",
                            "reason": "本次记录血压150/95mmHg，并伴胸闷不适，需列为本班重点交接事项。",
                            "suggestions": [
                                "请下一班复测血压，并记录复测时间和数值。",
                                "观察胸闷是否缓解，以及是否伴有头晕、气促、出汗等情况。",
                                "如不适持续或加重，及时联系值班医生。"
                            ],
                            "requires_handover": True,
                            "family_report_allowed": True,
                            "need_human_review": True
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        data = self._chat_json(messages=messages, temperature=0.2)
        data["suggestions"] = data.get("suggestions") or []
        data["requires_handover"] = bool(data.get("requires_handover"))
        data["family_report_allowed"] = bool(data.get("family_report_allowed", True))
        data["need_human_review"] = bool(data.get("need_human_review", True))
        if data.get("risk_level") not in ["normal", "low", "medium", "high"]:
            data["risk_level"] = "medium"
        data["privacy_protection"] = protected.get("privacy_metadata")
        return data

    def generate_shift_report(self, payload: dict[str, Any]) -> str:
        if self.client is None:
            return self._local_shift_report(payload)
        client = self._require_client()
        protected_payload, reverse_map = privacy_protector.protect_report_payload(payload)
        completion = client.chat.completions.create(
            model=settings.effective_text_model,
            temperature=0.3,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是养老院交班报告助手。请生成清晰、可执行的中文交接报告。"
                        "高风险事项置顶；每条必须包含老人、情况、已处理、接班建议。"
                        "不要编造没有提供的信息。"
                    ),
                },
                {"role": "user", "content": json.dumps(protected_payload, ensure_ascii=False)},
            ],
        )
        content = (completion.choices[0].message.content or "").strip()
        return privacy_protector.restore_pseudonyms(content, reverse_map)

    def generate_family_report(self, payload: dict[str, Any]) -> str:
        if self.client is None:
            return self._local_family_report(payload)
        client = self._require_client()
        protected_payload, reverse_map = privacy_protector.protect_report_payload(payload)
        completion = client.chat.completions.create(
            model=settings.effective_text_model,
            temperature=0.35,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是养老院家属日报助手。请用温和、客观、简洁的中文向家属说明老人当天状态。"
                        "不能透露其他老人信息；不能作医疗诊断；异常情况要说明已采取的护理动作和将持续关注。"
                    ),
                },
                {"role": "user", "content": json.dumps(protected_payload, ensure_ascii=False)},
            ],
        )
        content = (completion.choices[0].message.content or "").strip()
        return privacy_protector.restore_pseudonyms(content, reverse_map)


ai_provider = AIProvider()
