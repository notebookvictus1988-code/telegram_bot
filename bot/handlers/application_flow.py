from datetime import datetime
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.files import File

from applications.models import Application, ApplicationFile
from keyboards.main_kb import (
    confirm_kb,
    connection_type_kb,
    doc_type_kb,
    location_kb,
    phone_kb,
    start_kb,
)
from states.application_state import ApplicationStates

router = Router()


async def _download_tg_file(bot: Bot, file_id: str, temp_name: str) -> Path:
    temp_dir = Path(settings.MEDIA_ROOT) / "docs" / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    dest_path = temp_dir / temp_name

    tg_file = await bot.get_file(file_id)
    await bot.download_file(tg_file.file_path, destination=dest_path)
    return dest_path


@router.message(ApplicationStates.waiting_tax_id)
async def process_tax_id(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not (text.isdigit() and len(text) in (9, 14)):
        await message.answer("Xato! 9 raqamli STIR yoki 14 raqamli JSHSHIRni faqat raqamlarda kiriting:")
        return

    await state.update_data(tax_id=text)
    await state.set_state(ApplicationStates.waiting_phone)
    await message.answer(
        "Bog‘lanish uchun telefon raqamingizni yuboring:",
        reply_markup=phone_kb(),
    )


@router.message(ApplicationStates.waiting_phone)
async def process_phone(message: Message, state: FSMContext) -> None:
    phone = message.contact.phone_number if message.contact else (message.text or "").strip()
    cleaned = phone.replace(" ", "").replace("-", "")
    if not cleaned or len(cleaned) < 9:
        await message.answer(
            "Telefon raqam noto‘g‘ri. Tugma orqali yuboring yoki raqamni kiriting:",
            reply_markup=phone_kb(),
        )
        return

    await state.update_data(phone=phone)
    await state.set_state(ApplicationStates.waiting_connection_type)
    await message.answer(
        "Virtual kassa qaysi shoxobchaga ulanadi?",
        reply_markup=connection_type_kb(),
    )


@router.callback_query(ApplicationStates.waiting_connection_type, F.data.startswith("conn:"))
async def process_connection_type(callback: CallbackQuery, state: FSMContext) -> None:
    conn_type = callback.data.split(":", 1)[1]
    if conn_type not in dict(Application.ConnectionType.choices):
        await callback.answer("Noto‘g‘ri tanlov", show_alert=True)
        return

    await state.update_data(connection_type=conn_type)
    await state.set_state(ApplicationStates.waiting_doc_choice)
    await callback.message.answer("Shoxobcha hujjatini tanlang:", reply_markup=doc_type_kb())
    await callback.answer()


@router.callback_query(ApplicationStates.waiting_doc_choice, F.data.startswith("doc:"))
async def process_doc_choice(callback: CallbackQuery, state: FSMContext) -> None:
    doc_type = callback.data.split(":", 1)[1]
    if doc_type not in dict(Application.DocType.choices):
        await callback.answer("Noto‘g‘ri hujjat turi", show_alert=True)
        return

    await state.update_data(doc_type=doc_type)
    if doc_type == Application.DocType.CADASTRE:
        await state.set_state(ApplicationStates.waiting_cadastre_1)
        await callback.message.answer("Kadastr hujjatining 1-bet rasmini yuboring:")
    else:
        await state.set_state(ApplicationStates.waiting_lease_doc)
        await callback.message.answer("Ijara shartnomasini PDF yoki rasm shaklida yuboring:")
    await callback.answer()


@router.message(ApplicationStates.waiting_cadastre_1, F.photo)
async def process_cadastre_1(message: Message, state: FSMContext, bot: Bot) -> None:
    file_id = message.photo[-1].file_id
    temp_path = await _download_tg_file(
        bot, file_id, f"cad1_{message.from_user.id}_{datetime.now().strftime('%H%M%S')}.jpg"
    )
    await state.update_data(cadastre_1_path=str(temp_path))
    await state.set_state(ApplicationStates.waiting_cadastre_2)
    await message.answer("Kadastr hujjatining 2-bet rasmini yuboring:")


@router.message(ApplicationStates.waiting_cadastre_1)
async def invalid_cadastre_1(message: Message) -> None:
    await message.answer("Iltimos, kadastr 1-betini rasm (photo) ko‘rinishida yuboring.")


@router.message(ApplicationStates.waiting_cadastre_2, F.photo)
async def process_cadastre_2(message: Message, state: FSMContext, bot: Bot) -> None:
    file_id = message.photo[-1].file_id
    temp_path = await _download_tg_file(
        bot, file_id, f"cad2_{message.from_user.id}_{datetime.now().strftime('%H%M%S')}.jpg"
    )
    await state.update_data(cadastre_2_path=str(temp_path))
    await state.set_state(ApplicationStates.waiting_location)
    await message.answer(
        "Savdo shoxobchasi joylashgan nuqtani Telegram xaritasidan belgilab yuboring:",
        reply_markup=location_kb(),
    )


@router.message(ApplicationStates.waiting_cadastre_2)
async def invalid_cadastre_2(message: Message) -> None:
    await message.answer("Iltimos, kadastr 2-betini rasm (photo) ko‘rinishida yuboring.")


@router.message(ApplicationStates.waiting_lease_doc, F.photo | F.document)
async def process_lease_doc(message: Message, state: FSMContext, bot: Bot) -> None:
    if message.photo:
        file_id = message.photo[-1].file_id
        ext = ".jpg"
    else:
        doc = message.document
        mime = (doc.mime_type or "").lower()
        name = (doc.file_name or "").lower()
        if not (name.endswith(".pdf") or mime == "application/pdf" or mime.startswith("image/")):
            await message.answer("Faqat PDF yoki rasm fayl yuboring.")
            return
        file_id = doc.file_id
        ext = Path(doc.file_name).suffix if doc.file_name else ".pdf"

    temp_path = await _download_tg_file(
        bot, file_id, f"lease_{message.from_user.id}_{datetime.now().strftime('%H%M%S')}{ext}"
    )
    await state.update_data(lease_doc_path=str(temp_path))
    await state.set_state(ApplicationStates.waiting_location)
    await message.answer(
        "Savdo shoxobchasi joylashgan nuqtani Telegram xaritasidan belgilab yuboring:",
        reply_markup=location_kb(),
    )


@router.message(ApplicationStates.waiting_lease_doc)
async def invalid_lease_doc(message: Message) -> None:
    await message.answer("Ijara shartnomasini PDF yoki rasm shaklida yuboring.")


@router.message(ApplicationStates.waiting_location, F.location)
async def process_location(message: Message, state: FSMContext) -> None:
    await state.update_data(
        latitude=message.location.latitude,
        longitude=message.location.longitude,
    )
    data = await state.get_data()
    await state.set_state(ApplicationStates.confirming)

    conn_label = dict(Application.ConnectionType.choices).get(
        data.get("connection_type"), data.get("connection_type")
    )
    doc_label = dict(Application.DocType.choices).get(data.get("doc_type"), data.get("doc_type"))

    summary = (
        "<b>Arizani tekshiring:</b>\n"
        f"• STIR/JSHSHIR: <code>{data.get('tax_id')}</code>\n"
        f"• Telefon: {data.get('phone')}\n"
        f"• Ulanish turi: {conn_label}\n"
        f"• Hujjat turi: {doc_label}\n"
        f"• Lokatsiya: {data.get('latitude')}, {data.get('longitude')}"
    )
    await message.answer(summary, reply_markup=confirm_kb())


@router.message(ApplicationStates.waiting_location)
async def invalid_location(message: Message) -> None:
    await message.answer(
        "Iltimos, pastdagi tugma orqali lokatsiya yuboring.",
        reply_markup=location_kb(),
    )


@router.callback_query(ApplicationStates.confirming, F.data == "submit_app")
async def submit_application(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()

    missing = []
    if data.get("latitude") is None or data.get("longitude") is None:
        missing.append("shoxobcha lokatsiyasi")
    if data.get("doc_type") == Application.DocType.CADASTRE and not (
        data.get("cadastre_1_path") and data.get("cadastre_2_path")
    ):
        missing.append("kadastr hujjati (1- va 2-bet)")
    if data.get("doc_type") == Application.DocType.LEASE and not data.get("lease_doc_path"):
        missing.append("ijara shartnomasi")

    if missing:
        await callback.message.answer("Quyidagi ma’lumotlar to‘liq emas: " + ", ".join(missing))
        await callback.answer()
        return

    app_number = f"VK-{datetime.now().strftime('%Y%m%d%H%M%S')}-{callback.from_user.id}"

    @sync_to_async
    def save_application_with_files() -> Application:
        app = Application.objects.create(
            application_number=app_number,
            telegram_user_id=callback.from_user.id,
            telegram_username=callback.from_user.username,
            tax_id=data["tax_id"],
            phone=data["phone"],
            connection_type=data["connection_type"],
            doc_type=data["doc_type"],
            latitude=data["latitude"],
            longitude=data["longitude"],
        )

        files_to_attach: list[tuple[str, str]] = []
        if data.get("doc_type") == Application.DocType.CADASTRE:
            files_to_attach.append((ApplicationFile.FileKind.CADASTRE_1, data["cadastre_1_path"]))
            files_to_attach.append((ApplicationFile.FileKind.CADASTRE_2, data["cadastre_2_path"]))
        elif data.get("doc_type") == Application.DocType.LEASE:
            files_to_attach.append((ApplicationFile.FileKind.LEASE_DOC, data["lease_doc_path"]))

        for kind, raw_path in files_to_attach:
            p = Path(raw_path)
            if p.exists():
                with p.open("rb") as fh:
                    af = ApplicationFile(application=app, kind=kind)
                    af.file.save(p.name, File(fh), save=True)
                p.unlink(missing_ok=True)

        return app

    app = await save_application_with_files()
    await state.clear()

    mini_app_url = (getattr(settings, "MINI_APP_URL", "") or "").strip()
    if mini_app_url:
        sep = "&" if "?" in mini_app_url else "?"
        sign_url = f"{mini_app_url}{sep}app_number={app.application_number}"
        sign_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Hujjatni imzolash",
                        web_app=WebAppInfo(url=sign_url),
                    )
                ]
            ]
        )
        await callback.message.answer(
            f"Arizangiz qabul qilindi!\nAriza raqami: <b>{app.application_number}</b>\n\n"
            "Hujjatni imzolash uchun quyidagi tugmani bosing:",
            reply_markup=sign_kb,
        )
    else:
        await callback.message.answer(
            f"Arizangiz qabul qilindi!\nAriza raqami: <b>{app.application_number}</b>",
            reply_markup=start_kb(),
        )
    await callback.answer()