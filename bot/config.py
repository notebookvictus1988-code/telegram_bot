from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class BotConfig:
    token: str
    mini_app_url: str


def load_bot_config() -> BotConfig:
    token = os.getenv("BOT_TOKEN", "").strip()
    mini_app_url = os.getenv("MINI_APP_URL", "").strip()

    if not token:
        raise ValueError("Не задан BOT_TOKEN в переменных окружения (.env).")

    return BotConfig(
        token=token,
        mini_app_url=mini_app_url,
    )


config = load_bot_config()