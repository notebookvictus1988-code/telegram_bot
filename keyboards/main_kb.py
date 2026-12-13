from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo
)


def start_kb() -> ReplyKeyboardMarkup:
    """Главное меню с кнопкой запуска новой заявки."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Yangi ulanish")],
        ],
        resize_keyboard=True,
        input_field_placeholder="«Yangi ulanish» tugmasini bosing...",
    )


def phone_kb() -> ReplyKeyboardMarkup:
    """Клавиатура для отправки номера телефона через контакт Telegram."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Telefon raqamni yuborish", request_contact=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def connection_type_kb() -> InlineKeyboardMarkup:
    """Выбор типа подключения виртуальной кассы."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Yangi savdo shoxobchasi",
                    callback_data="conn:new_branch",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Mavjud shoxobchaga qo‘shimcha virtual kassa",
                    callback_data="conn:extra_cash",
                )
            ],
        ]
    )


def doc_type_kb() -> InlineKeyboardMarkup:
    """Выбор правоустанавливающего документа на торговую точку."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Kadastr",
                    callback_data="doc:cadastre",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Ijara shartnomasi",
                    callback_data="doc:lease",
                )
            ],
        ]
    )


def location_kb() -> ReplyKeyboardMarkup:
    """Клавиатура для отправки геолокации торговой точки."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Lokatsiya yuborish", request_location=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def confirm_kb() -> InlineKeyboardMarkup:
    """Кнопка финальной отправки заявки."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Yuborish",
                    callback_data="submit_app",
                )
            ]
        ]
    )


def sign_site_kb(url: str) -> InlineKeyboardMarkup:
    """Кнопка перехода на сайт для просмотра PDF и подписи (без Mini App)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Перейти на сайт и подписать",
                    url=url,
                )
            ]
        ]
    )


def sign_site_by_number_kb(
    app_number: str,
    base_url: str = "https://ваш-домен.uz/mini-app/",
) -> InlineKeyboardMarkup:
    """Формирует ссылку с app_number и возвращает кнопку перехода на сайт."""
    clean_base = base_url.rstrip("/")
    site_url = f"{clean_base}/?app_number={app_number}"
    return sign_site_kb(site_url)

def sign_mini_app_kb(url: str) -> InlineKeyboardMarkup:
    button = (
        InlineKeyboardButton(
            text="✍️ Hujjatni imzolash",
            web_app=WebAppInfo(url=url),
        )
        if url.startswith("https://")
        else InlineKeyboardButton(
            text="✍️ Hujjatni imzolash",
            url=url,
        )
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])
