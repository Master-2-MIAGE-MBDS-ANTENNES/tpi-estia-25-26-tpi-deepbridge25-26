from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    orthanc_url: str = Field(default="http://localhost:8042", alias="ORTHANC_URL")
    orthanc_username: str = Field(default="orthanc", alias="ORTHANC_USERNAME")
    orthanc_password: str = Field(default="orthanc", alias="ORTHANC_PASSWORD")
    database_url: str = Field(default="sqlite:///local.db", alias="DATABASE_URL")
    model_dir: str = Field(default="./LLM/models", alias="MODEL_DIR")
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
