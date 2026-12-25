"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Twiggy-Genie root directory (backend/app/core/config.py -> parents[3])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_DATASET_DIR = PROJECT_ROOT / "data" / "twiggy_genie_v1"


def redact_mongo_uri(uri: Optional[str]) -> str:
    """Return a credential-safe representation of a MongoDB connection URI."""
    if not uri:
        return "<unset>"
    try:
        parts = urlsplit(uri)
        if "@" in parts.netloc:
            _, host = parts.netloc.rsplit("@", 1)
            netloc = f"***:***@{host}"
        else:
            netloc = parts.netloc
        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except Exception:
        return "<redacted>"


class Settings(BaseSettings):
    """Central configuration resolved from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Twiggy Genie")
    app_env: str = Field(default="development")
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:6274,http://127.0.0.1:6274,"
            "https://twiggy-genie-frontend-kappa.vercel.app"
        )
    )

    # MongoDB Atlas
    mongodb_uri: Optional[SecretStr] = Field(default=None)
    mongodb_db_name: str = Field(default="twiggy_genie")
    mongodb_server_selection_timeout_ms: int = Field(default=8000, ge=1000, le=60000)

    # JWT Authentication
    jwt_secret_key: Optional[SecretStr] = Field(default=None)
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=120, ge=1, le=10080)
    eval_token_expire_minutes: int = Field(default=120, ge=1, le=10080)

    # Dataset path
    dataset_dir: Path = Field(default=DEFAULT_DATASET_DIR)

    # Commerce / ETA defaults (used in later checkpoints)
    delivery_avg_speed_kmph: float = Field(default=25.0, gt=0)
    base_handoff_minutes: float = Field(default=5.0, ge=0)
    order_lifecycle_step_seconds: int = Field(default=15, ge=1)
    high_value_approval_threshold_inr: float = Field(default=2000.0, gt=0)

    # MCP Streamable HTTP & Transport Security
    mcp_server_url: str = Field(default="http://localhost:8000/mcp")
    mcp_issuer_url: str = Field(default="http://localhost:8000")
    mcp_resource_server_url: str = Field(default="http://localhost:8000/mcp")
    mcp_allowed_hosts: str = Field(
        default=(
            "127.0.0.1:*,localhost:*,[::1]:*,"
            "twiggy-genie-backend-m955.onrender.com,"
            "twiggy-genie-backend-m955.onrender.com:*"
        )
    )
    mcp_allowed_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:6274,http://127.0.0.1:6274,"
            "https://twiggy-genie-backend-m955.onrender.com,"
            "https://twiggy-genie-frontend-kappa.vercel.app"
        )
    )
    render_external_hostname: Optional[str] = Field(default=None)
    frontend_origin: Optional[str] = Field(default=None)

    # Genie LLM Provider Configuration (gemini | groq | openrouter | deterministic)
    llm_provider: str = Field(default="gemini")
    llm_model: str = Field(default="gemini-3.1-flash-lite-preview")
    gemini_api_key: Optional[SecretStr] = Field(default=None)
    groq_api_key: Optional[SecretStr] = Field(default=None)
    openrouter_api_key: Optional[SecretStr] = Field(default=None)
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)

    @staticmethod
    def _clean_entries(raw: str, *, strip_trailing_slash: bool) -> list[str]:
        disallowed = {"*", "*:*", "http://*", "https://*", "http://*:*", "https://*:*"}
        cleaned: list[str] = []
        seen: set[str] = set()
        for entry in raw.split(","):
            val = entry.strip().strip("\"'").strip()
            if strip_trailing_slash:
                val = val.rstrip("/")
            if not val or val.lower() in disallowed:
                continue
            if val not in seen:
                seen.add(val)
                cleaned.append(val)
        return cleaned

    @property
    def cors_origins_list(self) -> list[str]:
        """Return non-empty parsed CORS origins list without trailing slashes or wildcards."""
        origins = self._clean_entries(self.cors_origins, strip_trailing_slash=True)
        if self.frontend_origin:
            for extra in self._clean_entries(self.frontend_origin, strip_trailing_slash=True):
                if extra not in origins:
                    origins.append(extra)
        return origins

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        """Return allowed Host headers for MCP DNS-rebinding protection."""
        hosts = self._clean_entries(self.mcp_allowed_hosts, strip_trailing_slash=False)
        if self.render_external_hostname:
            ext = self.render_external_hostname.strip().split("/")[0]
            if ext and ext not in {"*", "*:*"}:
                for candidate in (ext, f"{ext}:*"):
                    if candidate not in hosts:
                        hosts.append(candidate)
        return hosts

    @property
    def mcp_allowed_origins_list(self) -> list[str]:
        """Return exact trusted Origin headers for MCP DNS-rebinding protection without wildcards."""
        origins = self._clean_entries(self.mcp_allowed_origins, strip_trailing_slash=True)
        if self.frontend_origin:
            for extra in self._clean_entries(self.frontend_origin, strip_trailing_slash=True):
                if extra not in origins:
                    origins.append(extra)
        return origins

    def has_mongodb_uri(self) -> bool:
        """Return True when a non-empty MONGODB_URI is configured."""
        return bool(self.mongodb_uri and self.mongodb_uri.get_secret_value().strip())

    def get_mongodb_uri(self) -> str:
        """Return raw MONGODB_URI or raise ValueError if missing."""
        if not self.has_mongodb_uri():
            raise ValueError(
                "MONGODB_URI is not configured. Set MONGODB_URI in environment variables or .env."
            )
        return self.mongodb_uri.get_secret_value().strip()

    def masked_mongodb_uri(self) -> str:
        """Return MONGODB_URI with credentials redacted for safe logging."""
        raw = self.mongodb_uri.get_secret_value() if self.mongodb_uri else None
        return redact_mongo_uri(raw)

    def has_jwt_secret(self) -> bool:
        """Return True when a valid non-placeholder JWT_SECRET_KEY is configured."""
        if not self.jwt_secret_key:
            return False
        val = self.jwt_secret_key.get_secret_value().strip()
        return len(val) >= 32 and val != "replace-with-a-64-char-random-hex-secret"

    def get_jwt_secret(self) -> str:
        """Return JWT_SECRET_KEY or raise ValueError if missing or weak."""
        if not self.has_jwt_secret():
            raise ValueError(
                "JWT_SECRET_KEY is missing, placeholder, or shorter than 32 characters."
            )
        return self.jwt_secret_key.get_secret_value().strip()

    def get_llm_api_key(self, provider: Optional[str] = None) -> Optional[str]:
        """Return non-empty configured API key for the requested LLM provider, or None."""
        target = (provider or self.llm_provider or "").strip().lower()
        secret_map = {
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key,
        }
        secret = secret_map.get(target)
        if not secret:
            return None
        val = secret.get_secret_value().strip()
        if not val or val.startswith("your-") or val.startswith("replace-"):
            return None
        return val

    def has_llm_api_key(self, provider: Optional[str] = None) -> bool:
        """Return True if a usable non-placeholder API key is set for `provider`."""
        return self.get_llm_api_key(provider) is not None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
