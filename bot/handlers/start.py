from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from keyboards.main_kb import start_kb
from states.application_state import ApplicationStates

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Assalomu alaykum! Virtual kassaga ulanish uchun arizani boshlash tugmasini bosing.",
        reply_markup=start_kb(),
    )


@router.message(F.text == "Yangi ulanish")
async def begin_application(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(ApplicationStates.waiting_tax_id)
    await message.answer("9 raqamli STIR yoki 14 raqamli JSHSHIRni kiriting:")