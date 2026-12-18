import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, field_validator


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


class Settings(BaseModel):
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    retell_api_key: str = Field(alias="RETELL_API_KEY")
    retell_phone_number: str = Field(alias="RETELL_PHONE_NUMBER")
    retell_agent_id: str = Field(alias="RETELL_AGENT_ID")
    supabase_url: str = Field(alias="SUPABASE_URL")
    supabase_key: str = Field(alias="SUPABASE_KEY")

    @field_validator(
        "retell_api_key",
        "retell_phone_number",
        "retell_agent_id",
        "supabase_url",
        "supabase_key",
    )
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must be a non-empty string")
        return value.strip()

    @field_validator("anthropic_api_key")
    @classmethod
    def normalize_optional_text(cls, value: str) -> str:
        return (value or "").strip()

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env_map = {
        "ANTHROPIC_API_KEY": os.getenv("ANTHROPIC_API_KEY", ""),
        "RETELL_API_KEY": os.getenv("RETELL_API_KEY", ""),
        "RETELL_PHONE_NUMBER": os.getenv("RETELL_PHONE_NUMBER", ""),
        "RETELL_AGENT_ID": os.getenv("RETELL_AGENT_ID", ""),
        "SUPABASE_URL": os.getenv("SUPABASE_URL", ""),
        "SUPABASE_KEY": os.getenv("SUPABASE_KEY", ""),
    }
    try:
        return Settings.model_validate(env_map)
    except ValidationError as exc:
        missing = ", ".join(sorted([error["loc"][0] for error in exc.errors()]))
        raise RuntimeError(
            "Invalid environment configuration. "
            f"Set these variables in .env: {missing}"
        ) from exc


settings = get_settings()
