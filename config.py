import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(override=True)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)


@dataclass(frozen=True)
class Settings:
    secret_key: str = os.getenv("FLASK_SECRET_KEY", "trajetto-dev-secret-key")
    port: int = int(os.getenv("PORT", "5000"))
    debug: bool = os.getenv("FLASK_DEBUG", "true").lower() in {"1", "true", "yes", "sim"}

    supabase_url: str = os.getenv("SUPABASE_URL", "").strip()
    supabase_key: str = os.getenv("SUPABASE_KEY", "").strip()
    supabase_table_alunos: str = os.getenv("SUPABASE_TABLE_ALUNOS", "alunos")

    openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5.5")
    mock_openai: bool = os.getenv("MOCK_OPENAI", "false").lower() in {"1", "true", "yes", "sim"}

    linkdapi_key: str = os.getenv("LINKDAPI_KEY", "").strip()
    github_token: str = os.getenv("GITHUB_TOKEN", "").strip()

    local_storage_path: Path = DATA_DIR / "alunos_local.json"

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def openai_enabled(self) -> bool:
        return bool(self.openai_api_key) and not self.mock_openai


settings = Settings()
