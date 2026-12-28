from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./tripnest.db"
    # Built React app. Served by FastAPI when the folder exists.
    frontend_dir: str = str(ROOT / "frontend" / "dist")
    inventory_days: int = 365
    max_nights: int = 30
    weekend_surcharge: float = 0.20

    # AI planner. Without a key the planner uses its built-in rules parser.
    anthropic_api_key: str = ""
    ai_model: str = "claude-haiku-5-5"
    ai_timeout_seconds: float = 10.0
    ai_rate_limit_per_minute: int = 20


settings = Settings()
