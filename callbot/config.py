import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    telegram_token: str = field(repr=False)
    chat_ids: frozenset[int]
    source_bot_id: int | None
    cpu_threads: int
    model_cache_dir: Path

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(PROJECT_DIR / ".env")
        try:
            chat_ids = frozenset(
                int(value) for value in os.getenv("TELEGRAM_CHAT_IDS", "").split(",")
                if value.strip()
            )
            source_bot = os.getenv("TELEGRAM_SOURCE_BOT_ID", "").strip()
            source_bot_id = int(source_bot) if source_bot else None
            cpu_threads = int(os.getenv("GIGAAM_CPU_THREADS", "4"))
            if cpu_threads < 1 or (source_bot_id is not None and source_bot_id < 1):
                raise ValueError
        except ValueError:
            raise ValueError(
                "Проверь TELEGRAM_CHAT_IDS, TELEGRAM_SOURCE_BOT_ID и GIGAAM_CPU_THREADS."
            ) from None
        cache_dir = os.getenv("GIGAAM_CACHE_DIR", "").strip()
        return cls(
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            chat_ids=chat_ids,
            source_bot_id=source_bot_id,
            cpu_threads=cpu_threads,
            model_cache_dir=(
                Path(cache_dir).expanduser()
                if cache_dir
                else Path.home() / ".cache" / "gigaam"
            ),
        )
