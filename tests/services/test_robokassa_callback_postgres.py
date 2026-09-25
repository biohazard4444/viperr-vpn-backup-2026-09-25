"""Run only against the disposable viperr_robokassa_test database."""

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.database.models import RobokassaPayment, Subscription, Transaction, User
from app.services import robokassa_service


async def _no_op(*args, **kwargs):
    return None


class _Bot:
    async def send_message(self, **kwargs):
        return None


async def run_postgres_regression() -> None:
    if settings.POSTGRES_DB != 'viperr_robokassa_test':
        raise RuntimeError('Refusing to run payment callback regression outside disposable test database')

    from app.services.admin_notification_service import AdminNotificationService
    from app.services.subscription_service import SubscriptionService
    from app.utils import promo_offer

    async def _panel_user(*args, **kwargs):
        return object()

    robokassa_service._password2 = lambda: 'test-password-2'
    robokassa_service.emit_transaction_side_effects = _no_op
    promo_offer.consume_user_promo_offer = _no_op
    SubscriptionService.create_remnawave_user = _panel_user
    AdminNotificationService.send_subscription_purchase_notification = _no_op

    engine = create_async_engine(settings.get_database_url())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    tag = uuid.uuid4().hex[:10]

    async with factory() as db:
        user = User(telegram_id=None, email=f'robokassa-{tag}@example.invalid')
        db.add(user)
        await db.flush()
        subscription = Subscription(
            user_id=user.id,
            status='pending',
            is_trial=False,
            start_date=now,
            end_date=now + timedelta(days=30),
            traffic_limit_gb=100,
            device_limit=2,
            connected_squads=['test-squad'],
            remnawave_short_id=f'rk{tag}',
        )
        db.add(subscription)
        await db.flush()
        payment = RobokassaPayment(
            user_id=user.id,
            subscription_id=subscription.id,
            amount_kopeks=12530,
            status='pending',
            order_snapshot=robokassa_service._subscription_snapshot(subscription),
        )
        db.add(payment)
        await db.commit()
        payment_id, subscription_id = payment.id, subscription.id

    form = {'OutSum': '125.300000', 'InvId': str(payment_id)}
    form['SignatureValue'] = hashlib.md5(f'125.300000:{payment_id}:test-password-2'.encode()).hexdigest()
    async with factory() as db:
        assert not await robokassa_service.process_result_callback(db, {**form, 'OutSum': '125.31'}, _Bot())

    async def settle_once() -> bool:
        async with factory() as db:
            return await robokassa_service.process_result_callback(db, form, _Bot())

    assert await asyncio.gather(settle_once(), settle_once()) == [True, True]
    async with factory() as db:
        paid = await db.get(RobokassaPayment, payment_id)
        assert paid.status == 'paid'
        assert (await db.get(Subscription, subscription_id)).status == 'active'
        transaction_count = await db.scalar(
            select(func.count()).select_from(Transaction).where(Transaction.external_id == f'robokassa:{payment_id}')
        )
        assert transaction_count == 1

    await engine.dispose()


if __name__ == '__main__':
    asyncio.run(run_postgres_regression())
    print('Robokassa PostgreSQL callback regression passed')
