"""Isolated callback regression test; runnable with plain Python in the bot image."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles

from app.database.models import Base, RobokassaPayment, Subscription, Transaction, User
from app.services import robokassa_service


@compiles(JSONB, 'sqlite')
def _compile_jsonb_sqlite(element, compiler, **kwargs):
    return 'JSON'


async def _no_op(*args, **kwargs):
    return None


class _Bot:
    async def send_message(self, **kwargs):
        return None


async def run_callback_regression() -> None:
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    tables = [User.__table__, Subscription.__table__, Transaction.__table__, RobokassaPayment.__table__]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync_connection: Base.metadata.create_all(sync_connection, tables=tables))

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

    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    async with factory() as db:
        user = User(id=1001, telegram_id=1001)
        subscription = Subscription(
            id=2001,
            user_id=1001,
            status='pending',
            is_trial=False,
            start_date=now,
            end_date=now + timedelta(days=30),
            traffic_limit_gb=100,
            device_limit=2,
            connected_squads=['test-squad'],
            remnawave_short_id='test2001',
        )
        payment = RobokassaPayment(
            id=3001,
            user_id=1001,
            subscription_id=2001,
            amount_kopeks=12530,
            status='pending',
            order_snapshot=robokassa_service._subscription_snapshot(subscription),
        )
        db.add_all([user, subscription, payment])
        await db.commit()

        form = {'OutSum': '125.300000', 'InvId': '3001'}
        form['SignatureValue'] = hashlib.md5(b'125.300000:3001:test-password-2').hexdigest()
        assert not await robokassa_service.process_result_callback(db, {**form, 'OutSum': '125.31'}, _Bot())
        assert (await db.get(Subscription, 2001)).status == 'pending'

        assert await robokassa_service.process_result_callback(db, form, _Bot())
        assert await robokassa_service.process_result_callback(db, form, _Bot())
        assert (await db.get(Subscription, 2001)).status == 'active'
        assert (await db.scalar(select(func.count()).select_from(Transaction))) == 1
        assert (await db.get(Transaction, payment.transaction_id)).amount_kopeks == -12530

    await engine.dispose()


if __name__ == '__main__':
    asyncio.run(run_callback_regression())
    print('Robokassa callback regression passed')
