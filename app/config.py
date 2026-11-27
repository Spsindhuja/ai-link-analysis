from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Prospect Discovery API"
    app_version: str = "1.0.0"
    debug: bool = False

    google_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    tavily_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False
    )


settings = Settings()
