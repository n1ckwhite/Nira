import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    openrouter_api_key: str = field(default="", repr=False)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "nira.sqlite3"

    @property
    def provider(self) -> str:
        return "openrouter" if self.openrouter_api_key else "fake"

    @classmethod
    def from_env(cls) -> "Settings":
        default_dir = Path(__file__).resolve().parents[1] / "data"
        return cls(
            data_dir=Path(os.getenv("NIRA_DATA_DIR") or default_dir).expanduser().resolve(),
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        )
