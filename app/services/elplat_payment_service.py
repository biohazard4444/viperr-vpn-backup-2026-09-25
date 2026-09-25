"""Create and settle one-off ELPLAT SBP balance top-ups."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import ElplatPayment, PaymentMethod, TransactionType, User
from app.services.elplat_service import (
    ElplatClient,
    ElplatCredentials,
    ElplatError,
    callback_matches_order,
)


def client_from_settings() -> ElplatClient:
    if not settings.is_elplat_configured():
        raise ElplatError('ELPLAT is not configured')
    return ElplatClient(ElplatCredentials(
        login=settings.ELPLAT_LOGIN,
        password=settings.ELPLAT_PASSWORD,
        org_id=settings.ELPLAT_ORG_ID,
        gateway=settings.ELPLAT_GATEWAY,
    ))


async def create_topup(db: AsyncSession, *, user_id: int, amount_kopeks: int) -> tuple[ElplatPayment, str]:
    if not settings.is_elplat_enabled():
        raise ElplatError('ELPLAT is disabled')
    client = client_from_settings()
    if not settings.ELPLAT_MIN_AMOUNT_KOPEKS <= amount_kopeks <= settings.ELPLAT_MAX_AMOUNT_KOPEKS:
        raise ElplatError('Amount is outside configured ELPLAT limits')
    if not await db.get(User, user_id):
        raise ElplatError('User not found')

    order_id = uuid.uuid4().hex
    payment = ElplatPayment(user_id=user_id, order_id=order_id, amount_kopeks=amount_kopeks)
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    origin = settings.ELPLAT_PUBLIC_URL.rstrip('/')
    callback_url = f'{origin}/elplat/callback/{order_id}'
    page_url = f'{origin}/elplat/pay/{order_id}'
    try:
        qrc_id, qr_data = await client.create_dynamic_qr(
            callback=callback_url,
            amount_kopeks=amount_kopeks,
            payment_purpose=f'VIPERR VPN order {order_id}',
            ttl_minutes=settings.ELPLAT_QR_TTL_MINUTES,
        )
    except Exception:
        payment.status = 'failed'
        await db.commit()
        raise

    payment.qrc_id = qrc_id
    payment.qr_data = qr_data
    await db.commit()
    await db.refresh(payment)
    return payment, page_url


async def settle_callback(db: AsyncSession, *, order_id: str, payload: dict) -> bool:
    """Callback is the trigger; signed getPay confirms the unsigned event."""
    client = client_from_settings()
    payment = (await db.execute(
        select(ElplatPayment).where(ElplatPayment.order_id == order_id)
    )).scalar_one_or_none()
    if not payment or not payment.qrc_id:
        return False
    if payment.status == 'paid':
        return True
    if not callback_matches_order(
        payload,
        qrc_id=payment.qrc_id,
        amount_kopeks=payment.amount_kopeks,
        org_id=settings.ELPLAT_ORG_ID,
    ):
        return False

    status, ebl27 = await client.get_payment_status(payment.qrc_id)
    if status != 'ACWP' or not ebl27:
        return False

    locked = (await db.execute(
        select(ElplatPayment).where(ElplatPayment.id == payment.id).with_for_update()
    )).scalar_one()
    if locked.status == 'paid':
        return True
    if locked.status != 'pending' or locked.qrc_id != payment.qrc_id:
        return False
    user = (await db.execute(select(User).where(User.id == locked.user_id).with_for_update())).scalar_one_or_none()
    if not user:
        return False

    from app.database.crud.transaction import create_transaction, emit_transaction_side_effects

    transaction = await create_transaction(
        db,
        user_id=user.id,
        type=TransactionType.DEPOSIT,
        amount_kopeks=locked.amount_kopeks,
        description='Пополнение через СБП ЭЛПЛАТ',
        payment_method=PaymentMethod.ELPLAT,
        external_id=ebl27,
        is_completed=True,
        commit=False,
    )
    user.balance_kopeks += locked.amount_kopeks
    user.has_made_first_topup = True
    locked.status = 'paid'
    locked.ebl27 = ebl27
    locked.transaction_id = transaction.id
    locked.paid_at = datetime.now(UTC)
    await db.commit()

    await emit_transaction_side_effects(
        db,
        transaction,
        amount_kopeks=locked.amount_kopeks,
        user_id=user.id,
        type=TransactionType.DEPOSIT,
        payment_method=PaymentMethod.ELPLAT,
        external_id=ebl27,
        description='Пополнение через СБП ЭЛПЛАТ',
    )
    return True
