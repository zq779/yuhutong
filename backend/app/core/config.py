from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "语护通护理记录与交接试用版"
    app_version: str = "3.0.0-trial"

    # 文本整理服务供应商。默认使用 qwen，保留兼容写法便于后续扩展。
    ai_provider: str = "qwen"

    # 阿里云百炼兼容接口。
    # 国内北京地域通常用 https://dashscope.aliyuncs.com/compatible-mode/v1
    # 国际站可改为 https://dashscope-intl.aliyuncs.com/compatible-mode/v1
    qwen_api_key: str | None = None
    qwen_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_text_model: str = "qwen-plus"

    # 语音转写配置。
    dashscope_api_key: str | None = None
    dashscope_asr_model: str = "paraformer-realtime-v2"
    dashscope_asr_sample_rate: int = 16000

    # 兼容旧版环境变量。
    openai_api_key: str | None = None
    openai_text_model: str = "gpt-4o-mini"
    openai_asr_model: str = "gpt-4o-mini-transcribe"

    database_url: str = "sqlite:///./yuhutong.db"
    secret_key: str = "change-this-secret-in-production"
    access_token_expire_minutes: int = 720
    upload_dir: str = "./app/uploads"
    auto_seed: bool = True
    cors_origins: str = "*"

    # 安全与隐私配置
    privacy_trial_mode: bool = True
    allow_family_raw_records: bool = False
    max_audio_upload_mb: int = 20
    allowed_audio_suffixes: str = ".wav,.mp3,.m4a,.webm,.aac"
    data_retention_days: int = 30
    require_https: bool = False
    trusted_hosts: str = "*"

    # 个性化本地差分隐私配置。
    # 该机制用于数据发送到外部文本整理服务前的本地扰动与脱敏，不影响本地护理记录留痕。
    personalized_ldp_enabled: bool = True
    ldp_epsilon_identifier: float = 0.8
    ldp_epsilon_health_tag: float = 1.0
    ldp_epsilon_vital: float = 3.0
    ldp_epsilon_text: float = 2.0
    ldp_epsilon_report: float = 2.5

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def effective_llm_api_key(self) -> str | None:
        if self.ai_provider.lower() == "qwen":
            return self.qwen_api_key or self.dashscope_api_key
        return self.openai_api_key

    @property
    def effective_llm_base_url(self) -> str | None:
        if self.ai_provider.lower() == "qwen":
            return self.qwen_base_url
        return None

    @property
    def effective_text_model(self) -> str:
        if self.ai_provider.lower() == "qwen":
            return self.qwen_text_model
        return self.openai_text_model

    @property
    def effective_asr_api_key(self) -> str | None:
        if self.ai_provider.lower() == "qwen":
            return self.dashscope_api_key or self.qwen_api_key
        return self.openai_api_key

    @property
    def allowed_audio_suffix_list(self) -> list[str]:
        return [item.strip().lower() for item in self.allowed_audio_suffixes.split(",") if item.strip()]

    @property
    def trusted_host_list(self) -> List[str]:
        if self.trusted_hosts.strip() == "*":
            return ["*"]
        return [item.strip() for item in self.trusted_hosts.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> List[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
