from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "ITJuzi Data Service"
    APP_ENV: str = "development"
    DATABASE_URL: str = "sqlite:///./data/itjuzi_data.db"
    CRAWLER_API_TOKEN: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    AI_MODEL_FAST: str = "google/gemini-3-flash-preview:online"
    AI_MODEL_PRO: str = "google/gemini-3.1-pro-preview:online"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    API_PORT: int = 8101

    @property
    def cors_origins(self) -> list[str]:
        if self.APP_ENV != "production":
            return ["*"]
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]


settings = Settings()
