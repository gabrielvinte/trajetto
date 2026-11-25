import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

# O ambiente de implantação tem precedência sobre a configuração local.
load_dotenv(dotenv_path=ENV_FILE, override=False)

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


@dataclass(frozen=True)
class Settings:
    secret_key: str = os.getenv("FLASK_SECRET_KEY", "")
    environment: str = os.getenv("APP_ENV", "development").strip().lower()
    public_origin: str = os.getenv("PUBLIC_ORIGIN", "http://127.0.0.1:5000").strip().rstrip("/")
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    google_owner_email: str = os.getenv("GOOGLE_OWNER_EMAIL", "").strip().lower()
    port: int = int(os.getenv("PORT", "5000"))
    debug: bool = os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes", "sim"}

    supabase_url: str = os.getenv("SUPABASE_URL", "").strip()
    supabase_key: str = os.getenv("SUPABASE_KEY", "").strip()
    supabase_table_alunos: str = os.getenv("SUPABASE_TABLE_ALUNOS", "alunos")
    supabase_store_raw_data: bool = os.getenv("SUPABASE_STORE_RAW_DATA", "").lower() == "true"

    iflow_webhook_url: str = os.getenv("IFLOW_WEBHOOK_URL", "").strip()
    iflow_allow_local_http: bool = os.getenv("IFLOW_ALLOW_LOCAL_HTTP", "false").lower() == "true"
    iflow_api_key: str = os.getenv("IFLOW_API_KEY", "").strip()
    iflow_secret: str = os.getenv("IFLOW_SECRET", "").strip()
    iflow_application_name: str = os.getenv("IFLOW_APPLICATION_NAME", "Trajetto").strip()
    iflow_provider: str = os.getenv("IFLOW_PROVIDER", "chatgpt").strip()
    iflow_timeout_seconds: int = max(1, int(os.getenv("IFLOW_TIMEOUT_SECONDS", "120")))

    linkdapi_key: str = os.getenv("LINKDAPI_KEY", "").strip()
    github_token: str = os.getenv("GITHUB_TOKEN", "").strip()
    orcid_access_token: str = os.getenv("ORCID_ACCESS_TOKEN", "").strip()

    local_storage_path: Path = DATA_DIR / "alunos_local.json"
    auth_database_path: Path = DATA_DIR / "access.sqlite3"
    session_hours: int = min(24, max(1, int(os.getenv("SESSION_HOURS", "8"))))
    secure_cookies: bool = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def missing_agent_settings(self) -> list[str]:
        required = {
            "IFLOW_WEBHOOK_URL": self.iflow_webhook_url,
            "IFLOW_API_KEY": self.iflow_api_key,
            "IFLOW_SECRET": self.iflow_secret,
            "IFLOW_APPLICATION_NAME": self.iflow_application_name,
            "IFLOW_PROVIDER": self.iflow_provider,
        }
        return [name for name, value in required.items() if not value]

    @property
    def iflow_enabled(self) -> bool:
        return not self.missing_agent_settings

    @property
    def linkdapi_key_fingerprint(self) -> str:
        """Identificador seguro para conferir qual chave foi carregada sem expô-la."""
        if not self.linkdapi_key:
            return "ausente"
        return hashlib.sha256(self.linkdapi_key.encode("utf-8")).hexdigest()[:12]


settings = Settings()
