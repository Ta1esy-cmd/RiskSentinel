import os
from pydantic_settings import BaseSettings


class RiskDetectionSettings(BaseSettings):
    RISK_ENGINE_API_KEY: str = ""
    RISK_ENGINE_BASE_URL: str = "https://api.deepseek.com"
    RISK_ENGINE_MODEL_NAME: str = "deepseek-chat"

    BATCH_SIZE: int = 10
    MAX_ITEMS: int = 50
    RISK_THRESHOLD: float = 0.7
    SENSITIVE_THRESHOLD: float = 0.6
    ENTERTAINMENT_THRESHOLD: float = 0.75

    DB_DIALECT: str = "postgresql"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_NAME: str = "bettafish"

    LLM_REQUEST_TIMEOUT: str = "1800"

    class Config:
        env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        extra = "ignore"


risk_settings = RiskDetectionSettings()
