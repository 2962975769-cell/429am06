import os
from datetime import date, datetime
from functools import lru_cache
from typing import Optional
from pydantic import BaseSettings, Field


class Settings(BaseSettings):
    app_name: str = "个人健康数据仪表盘"
    app_version: str = "2.0.0"
    debug: bool = Field(default_factory=lambda: os.getenv("HEALTH_DEBUG", "false").lower() == "true")
    
    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "HEALTH_DB_URL",
            f"sqlite:///{os.path.join(os.path.dirname(__file__), '..', 'health_data.db')}"
        )
    )
    
    secret_key: str = Field(
        default_factory=lambda: os.getenv("HEALTH_SECRET_KEY", "dev-secret-key-change-in-production")
    )
    
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7
    
    max_records_per_query: int = 10000
    default_page_size: int = 50
    
    log_level: str = Field(
        default_factory=lambda: os.getenv("HEALTH_LOG_LEVEL", "INFO")
    )
    log_file: Optional[str] = Field(
        default_factory=lambda: os.getenv("HEALTH_LOG_FILE", None)
    )
    
    apple_health_client_id: Optional[str] = Field(
        default_factory=lambda: os.getenv("APPLE_HEALTH_CLIENT_ID", None)
    )
    apple_health_client_secret: Optional[str] = Field(
        default_factory=lambda: os.getenv("APPLE_HEALTH_CLIENT_SECRET", None)
    )
    
    google_fit_client_id: Optional[str] = Field(
        default_factory=lambda: os.getenv("GOOGLE_FIT_CLIENT_ID", None)
    )
    google_fit_client_secret: Optional[str] = Field(
        default_factory=lambda: os.getenv("GOOGLE_FIT_CLIENT_SECRET", None)
    )
    
    ml_model_path: str = Field(
        default_factory=lambda: os.getenv("HEALTH_ML_MODEL_PATH", "./ml_models")
    )
    enable_ml_prediction: bool = Field(
        default_factory=lambda: os.getenv("HEALTH_ENABLE_ML", "true").lower() == "true"
    )
    
    max_api_retries: int = 3
    api_timeout_seconds: int = 30
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
