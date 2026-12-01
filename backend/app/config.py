import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", ""))
    jwt_minutes: int = field(default_factory=lambda: _int("JWT_MINUTES", 60))
    model_path: str = field(default_factory=lambda: os.getenv("MODEL_PATH", "/models/model.joblib"))
    admin_username: str = field(default_factory=lambda: os.getenv("ADMIN_USERNAME", ""))
    admin_password: str = field(default_factory=lambda: os.getenv("ADMIN_PASSWORD", ""))
    cors_origins: list[str] = field(
        default_factory=lambda: [o for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o]
    )
    max_upload_bytes: int = field(default_factory=lambda: _int("MAX_UPLOAD_BYTES", 20 * 1024 * 1024))
    max_csv_rows: int = field(default_factory=lambda: _int("MAX_CSV_ROWS", 50_000))
    ingest_per_minute: int = field(default_factory=lambda: _int("RATE_INGEST_PER_MINUTE", 600))
    upload_per_minute: int = field(default_factory=lambda: _int("RATE_UPLOAD_PER_MINUTE", 5))
    login_per_minute: int = field(default_factory=lambda: _int("RATE_LOGIN_PER_MINUTE", 10))

    def check(self) -> None:
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is required")
        if len(self.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be at least 32 characters")
        if self.admin_password and len(self.admin_password) < 12:
            raise RuntimeError("ADMIN_PASSWORD must be at least 12 characters")
