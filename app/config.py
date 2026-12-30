import os
from dataclasses import dataclass, field
from pathlib import Path

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODEL = "openrouter/free"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    openrouter_api_key: str = field(default="", repr=False)
    max_retry_after: int = 5

    @property
    def database_path(self) -> Path:
        return self.data_dir / "nira.sqlite3"

    @property
    def provider(self) -> str:
        return "openrouter" if self.openrouter_api_key else "fake"

    @classmethod
    def from_env(cls) -> "Settings":
        default_dir = Path(__file__).resolve().parents[1] / "data"
        key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if key:
            url = os.getenv("OPENROUTER_BASE_URL", OPENROUTER_BASE_URL).strip().rstrip("/")
            model = os.getenv("OPENROUTER_MODEL", OPENROUTER_MODEL).strip()
            if url != OPENROUTER_BASE_URL or model != OPENROUTER_MODEL:
                raise ValueError("Only OpenRouter with openrouter/free is supported")
        delay = os.getenv("OPENROUTER_MAX_RETRY_AFTER", "5").strip() if key else "5"
        if not (delay.isascii() and delay.isdecimal() and len(delay) <= 2 and int(delay) <= 60):
            raise ValueError("OPENROUTER_MAX_RETRY_AFTER must be 0..60 seconds")
        return cls(
            data_dir=Path(os.getenv("NIRA_DATA_DIR") or default_dir).expanduser().resolve(),
            openrouter_api_key=key,
            max_retry_after=int(delay),
        )
