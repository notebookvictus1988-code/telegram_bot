from urllib.parse import urlencode

from aiogram import Bot, Router

from bot.config import config
from keyboards.main_kb import sign_mini_app_kb

router = Router()


def build_mini_app_signing_url(app_id: int, pdf_url: str, pdf_hash: str) -> str:
    query = urlencode(
        {
            "app_id": app_id,
            "pdf_url": pdf_url,
            "pdf_hash": pdf_hash,
        }
    )
    separator = "&" if "?" in config.mini_app_url else "?"
    return f"{config.mini_app_url}{separator}{query}"


async def send_signing_request(
    bot: Bot,
    chat_id: int,
    app_id: int,
    app_number: str,
    pdf_url: str,
    pdf_hash: str,
) -> None:
    if not config.mini_app_url:
        raise ValueError("MINI_APP_URL sozlanmagan.")

    url = build_mini_app_signing_url(app_id=app_id, pdf_url=pdf_url, pdf_hash=pdf_hash)
    await bot.send_message(
        chat_id=chat_id,
        text=(
            f"<b>{app_number}</b> raqamli arizangiz bo‘yicha hujjat tayyorlandi.\n"
            "Hujjatni ko‘rib chiqib, barmog‘ingiz bilan imzolang:"
        ),
        reply_markup=sign_mini_app_kb(url),
    )


async def notify_application_signed(bot: Bot, chat_id: int, app_number: str) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text=f"<b>{app_number}</b> raqamli arizangiz muvaffaqiyatli imzolandi!",
    )