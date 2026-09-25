"""Telegram balance top-up flow for НКО ЭЛПЛАТ SBP."""

import html

import structlog
from aiogram import types
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import User
from app.keyboards.topup_amounts import get_topup_amount_keyboard
from app.services.elplat_payment_service import create_topup
from app.states import BalanceStates
from app.utils.decorators import error_handler


logger = structlog.get_logger(__name__)


@error_handler
async def start_elplat_topup(
    callback: types.CallbackQuery, db_user: User, db: AsyncSession, state: FSMContext,
) -> None:
    if not settings.is_elplat_enabled():
        await callback.answer('СБП сейчас недоступна', show_alert=True)
        return
    if getattr(db_user, 'restriction_topup', False):
        reason = html.escape(getattr(db_user, 'restriction_reason', None) or 'Действие ограничено')
        await callback.message.answer(f'Пополнение ограничено: {reason}', parse_mode='HTML')
        await callback.answer()
        return
    await state.set_state(BalanceStates.waiting_for_amount)
    await state.update_data(payment_method='elplat')
    keyboard = await get_topup_amount_keyboard('elplat', db_user.language, db=db)
    await callback.message.answer(
        '🏦 <b>Пополнение по СБП</b>\n\nВведите сумму в рублях или выберите вариант ниже.',
        parse_mode='HTML',
        reply_markup=keyboard,
    )
    await callback.answer()


@error_handler
async def process_elplat_payment_amount(
    message: types.Message,
    db_user: User,
    db: AsyncSession,
    amount_kopeks: int,
    state: FSMContext,
) -> None:
    if not settings.is_elplat_enabled() or getattr(db_user, 'restriction_topup', False):
        await message.answer('СБП сейчас недоступна для этого аккаунта.')
        return
    try:
        payment, page_url = await create_topup(db, user_id=db_user.id, amount_kopeks=amount_kopeks)
    except Exception as error:
        logger.warning('ELPLAT QR creation failed', error_type=type(error).__name__)
        await message.answer('Не удалось создать платёж СБП. Попробуйте позже или обратитесь в поддержку.')
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='🏦 Открыть оплату СБП', url=page_url)],
        [InlineKeyboardButton(text='📱 Оплатить в приложении банка', url=payment.qr_data)],
        [InlineKeyboardButton(text='⬅️ К балансу', callback_data='menu_balance')],
    ])
    await message.answer(
        f'Счёт на {amount_kopeks / 100:.2f} ₽ создан. '
        'На странице оплаты есть QR код и кнопка для оплаты с этого телефона. '
        'После подтверждения платежа баланс пополнится автоматически.',
        reply_markup=keyboard,
    )
    await state.clear()
