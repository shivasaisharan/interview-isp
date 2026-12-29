import os
import secrets
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
_DEV_KEY_PATH = BASE_DIR / ".runtime_dev_key"

_INSECURE_SECRET_PLACEHOLDERS = {
    "",
    "change-me",
    "secret",
    "your-secret-key",
    "smart-recruit-production-grade-jwt-secret-key-2026-secure",
}


def _resolve_runtime_secret(env_name: str, explicit_secret: str) -> str:
    """Resolve JWT signing key from environment, refusing insecure defaults in production."""
    cleaned = (explicit_secret or "").strip()
    is_prod = env_name.strip().lower() in {"production", "prod"}

    if is_prod:
        if cleaned in _INSECURE_SECRET_PLACEHOLDERS or len(cleaned) < 32:
            raise RuntimeError(
                "Invalid production security configuration: SECRET_KEY must be set in environment "
                "with at least 32 high-entropy characters when ENVIRONMENT=production."
            )
        return cleaned

    if cleaned and cleaned not in _INSECURE_SECRET_PLACEHOLDERS:
        return cleaned

    # Development/test fallback: persist ephemeral key outside source code (.gitignore'd)
    if _DEV_KEY_PATH.exists():
        stored = _DEV_KEY_PATH.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored

    generated = secrets.token_urlsafe(48)
    try:
        _DEV_KEY_PATH.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    print("[Security Notice] SECRET_KEY env var not set; using local .runtime_dev_key for development only.")
    return generated


class Settings(BaseSettings):
    PROJECT_NAME: str = "End-to-End"
    VERSION: str = "2.0.0"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    # Secret Key for fallback JWT (loaded from env; production validates strictly)
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Supabase Configuration
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    SUPABASE_JWT_SECRET: str = os.getenv("SUPABASE_JWT_SECRET", "")
    SUPABASE_JWT_ISSUER: str = os.getenv("SUPABASE_JWT_ISSUER", "")

    # Database: SQLite for local dev/testing; override via DATABASE_URL for PostgreSQL
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'smart_recruit_prod.db'}")

    # File Uploads
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    # Gemini AI configuration
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
        "*"
    ]

    def model_post_init(self, __context) -> None:
        self.SECRET_KEY = _resolve_runtime_secret(self.ENVIRONMENT, self.SECRET_KEY)
        if self.is_production and not self.is_supabase_enabled:
            print("[Config Notice] Production running without Supabase credentials configured.")
        if self.is_production and self.DATABASE_URL.startswith("sqlite"):
            raise RuntimeError(
                "Invalid production database configuration: SQLite cannot be used when ENVIRONMENT=production. "
                "Set DATABASE_URL to PostgreSQL."
            )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in {"production", "prod"}

    @property
    def is_supabase_enabled(self) -> bool:
        return bool(
            self.SUPABASE_URL
            and not self.SUPABASE_URL.startswith("https://your-project")
            and self.SUPABASE_SERVICE_ROLE_KEY
            and not self.SUPABASE_SERVICE_ROLE_KEY.startswith("your-")
            and "YOUR_BACKEND_ONLY_SECRET" not in self.SUPABASE_SERVICE_ROLE_KEY
        )

    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="ignore")


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
