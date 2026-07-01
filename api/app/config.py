from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    CELERY_BROKER_URL: str
    CELERY_RESULT_BACKEND: str
    GEMINI_API_KEY: str
    LLM_MODEL: str = "gemini-2.5-flash-lite"
    UPLOAD_DIR: str = "/app/data/uploads"
    MAX_UPLOAD_MB: int = 10

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
