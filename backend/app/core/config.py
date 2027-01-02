from functools import lru_cache
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_NAME: str = "TAIP API"
    ENVIRONMENT: str = "development"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    # Port of the internal Prometheus metrics server; 0 disables it.
    METRICS_PORT: int = Field(default=0, ge=0, le=65535)

    # Database parts (used to build DATABASE_URL if not explicitly passed)
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = ""
    DB_USER: str = ""
    DB_PASSWORD: str = ""
    DATABASE_URL: str | None = None

    # Supabase
    SUPABASE_URL: str
    SUPABASE_KEY: SecretStr | None = None
    SUPABASE_SERVICE_ROLE_KEY: SecretStr | None = None
    SUPABASE_BUCKET: str = "documents"
    SUPABASE_PDF_BUCKET: str | None = None

    # Redis & ARQ worker
    REDIS_URL: str = "redis://localhost:6379/0"
    ARQ_MAX_JOBS: int = Field(default=10, ge=1)
    ARQ_JOB_TIMEOUT: int = Field(default=300, ge=10)
    ARQ_MAX_TRIES: int = Field(default=3, ge=1)
    ARQ_KEEP_RESULT: int = Field(default=3600, ge=0)

    # Cache TTLs (in seconds)
    CACHE_DEFAULT_TTL: int = Field(default=300, ge=1)
    CACHE_MATERIALS_TTL: int = Field(default=900, ge=1)
    CACHE_GENERATION_TTL: int = Field(default=86400, ge=1)

    # Groq LLM & generation limits
    GROQ_KEY: SecretStr | None = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0)
    MAX_SOURCE_CHARS: int = Field(default=30_000, ge=500)
    DEFAULT_PAGE_SPAN: int = Field(default=10, ge=1)

    @model_validator(mode="after")
    def _populate_derived_fields(self) -> "Settings":
        if not self.DATABASE_URL and all(
            [self.DB_HOST, self.DB_NAME, self.DB_USER, self.DB_PASSWORD]
        ):
            url = URL.create(
                drivername="postgresql+psycopg",
                username=self.DB_USER,
                password=self.DB_PASSWORD,
                host=self.DB_HOST,
                port=self.DB_PORT,
                database=self.DB_NAME,
            )
            self.DATABASE_URL = url.render_as_string(hide_password=False)

        if not self.DATABASE_URL:
            raise ValueError(
                "DATABASE_URL could not be built: set DATABASE_URL or DB_HOST, DB_NAME, DB_USER, DB_PASSWORD."
            )

        if self.SUPABASE_KEY is None and self.SUPABASE_SERVICE_ROLE_KEY is not None:
            self.SUPABASE_KEY = self.SUPABASE_SERVICE_ROLE_KEY
        if self.SUPABASE_KEY is None:
            raise ValueError("Set SUPABASE_KEY or SUPABASE_SERVICE_ROLE_KEY.")

        if self.SUPABASE_PDF_BUCKET and self.SUPABASE_BUCKET == "documents":
            self.SUPABASE_BUCKET = self.SUPABASE_PDF_BUCKET

        if self.GROQ_KEY is None:
            raise ValueError("Set GROQ_KEY.")

        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings: Settings = get_settings()