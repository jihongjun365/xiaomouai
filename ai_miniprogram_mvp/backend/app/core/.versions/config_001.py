"""应用配置，使用 pydantic-settings 从环境变量 / .env 文件读取."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局应用配置.

    所有字段均可通过环境变量或 .env 文件覆盖，参见 .env.example。
    """

    app_name: str = "AI内容创作小程序后端"
    env: str = "development"

    # --- Database ---
    # 生产环境请使用真实的 MySQL 连接串，并通过安全的密钥管理服务注入，不要写入代码库。
    # 示例：mysql+aiomysql://user:password@host:3306/dbname
    database_url: str = "mysql+aiomysql://root:root@localhost:3306/ai_content_mvp"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- JWT ---
    # 生产环境必须替换为随机生成的高强度密钥（例如 openssl rand -hex 32），并通过密钥管理系统注入。
    jwt_secret_key: str = "CHANGE_ME_IN_PRODUCTION"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    # --- WeChat Mini Program ---
    # 生产环境需要在微信公众平台申请真实的 AppID / AppSecret，并通过密钥管理系统注入，
    # 严禁硬编码在代码或提交到版本库。
    wx_app_id: str = "YOUR_WX_APPID"
    wx_app_secret: str = "YOUR_WX_APPSECRET"
    wx_code2session_url: str = "https://api.weixin.qq.com/sns/jscode2session"

    # --- LLM ---
    # llm_provider: "mock"（默认，本地开发用）/ "deepseek" / "qwen"（生产环境按需实现）
    # 生产环境 llm_api_key 必须替换为真实的 DeepSeek / 通义千问 API Key，并通过密钥管理系统注入。
    llm_provider: str = "mock"
    llm_api_key: str = "YOUR_LLM_API_KEY"
    llm_api_base: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"

    # --- Credits ---
    credit_freeze_timeout_seconds: int = 300
    credit_freeze_scan_interval_seconds: int = 60
    max_enabled_skills_per_user: int = 10

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """返回缓存的 Settings 单例."""
    return Settings()


settings = get_settings()
