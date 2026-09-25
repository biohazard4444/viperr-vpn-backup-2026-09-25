"""Robokassa one-time invoices for simple subscription purchases."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.crud.transaction import create_transaction, emit_transaction_side_effects
from app.database.models import (
    PaymentMethod,
    RobokassaPayment,
    Subscription,
    SubscriptionStatus,
    TransactionType,
    User,
)


logger = structlog.get_logger(__name__)
CREATE_INVOICE_URL = 'https://services.robokassa.ru/InvoiceServiceWebApi/api/CreateInvoice'


def _valid_invoice_response(body: Any, invoice_id: int) -> bool:
    """Reject a successful-looking response for another order or an unexpected URL."""
    if not isinstance(body, dict) or body.get('isSuccess') is not True:
        return False
    if type(body.get('invId')) is not int or body['invId'] != invoice_id:
        return False
    if not isinstance(body.get('id'), str) or not body['id']:
        return False
    url = body.get('url')
    if not isinstance(url, str):
        return False
    parsed = urlparse(url)
    return parsed.scheme == 'https' and parsed.hostname == 'auth.robokassa.ru' and not parsed.username and not parsed.password


class RobokassaError(RuntimeError):
    pass


def _password1() -> str:
    return settings.ROBOKASSA_TEST_PASSWORD1 if settings.ROBOKASSA_TEST_MODE else settings.ROBOKASSA_PASSWORD1


def _password2() -> str:
    return settings.ROBOKASSA_TEST_PASSWORD2 if settings.ROBOKASSA_TEST_MODE else settings.ROBOKASSA_PASSWORD2


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')


def make_invoice_jwt(payload: dict[str, Any], *, merchant_login: str, password1: str) -> str:
    """Build the HMAC-MD5 JWT required by the official Invoice API."""
    header = {'typ': 'JWT', 'alg': 'MD5'}
    encoded_header = _b64url(json.dumps(header, separators=(',', ':')).encode())
    encoded_payload = _b64url(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode())
    signing_input = f'{encoded_header}.{encoded_payload}'
    signature = hmac.new(
        f'{merchant_login}:{password1}'.encode(), signing_input.encode('ascii'), hashlib.md5
    ).digest()
    return f'{signing_input}.{_b64url(signature)}'


def result_signature_valid(form: dict[str, str], password2: str) -> bool:
    out_sum = form.get('OutSum', '')
    invoice_id = form.get('InvId', '') or form.get('InvID', '')
    supplied = form.get('SignatureValue', '')
    if not out_sum or not invoice_id or not supplied:
        return False
    custom_fields = sorted(
        (key, value) for key, value in form.items() if key.lower().startswith('shp_')
    )
    signature_source = ':'.join([out_sum, invoice_id, password2, *(f'{key}={value}' for key, value in custom_fields)])
    expected = hashlib.md5(signature_source.encode('utf-8')).hexdigest()
    return hmac.compare_digest(supplied.lower(), expected.lower())


def _amount_kopeks(value: str) -> int | None:
    try:
        amount = Decimal(value) * 100
    except (InvalidOperation, TypeError):
        return None
    if not amount.is_finite() or amount != amount.to_integral_value() or amount <= 0:
        return None
    return int(amount)


def _subscription_snapshot(subscription: Subscription) -> dict[str, Any]:
    duration_seconds = (
        int((subscription.end_date - subscription.start_date).total_seconds())
        if subscription.start_date and subscription.end_date else None
    )
    return {
        'device_limit': subscription.device_limit,
        'traffic_limit_gb': subscription.traffic_limit_gb,
        'connected_squads': sorted(subscription.connected_squads or []),
        'duration_seconds': duration_seconds,
    }


async def create_subscription_invoice(
    db: AsyncSession,
    *,
    user_id: int,
    subscription_id: int,
    amount_kopeks: int,
    period_days: int,
) -> RobokassaPayment:
    if not settings.is_robokassa_enabled():
        raise RobokassaError('Robokassa is not configured or disabled')
    if amount_kopeks <= 0:
        raise RobokassaError('Invoice amount must be positive')

    subscription = await db.get(Subscription, subscription_id)
    if not subscription or subscription.user_id != user_id or subscription.status != SubscriptionStatus.PENDING.value:
        raise RobokassaError('Pending subscription was not found')
    if not await db.get(User, user_id):
        raise RobokassaError('User was not found')
    snapshot = _subscription_snapshot(subscription)
    if snapshot['duration_seconds'] != period_days * 86400:
        raise RobokassaError('Subscription duration does not match the invoice')

    existing = (await db.execute(
        select(RobokassaPayment).where(
            RobokassaPayment.subscription_id == subscription_id,
            RobokassaPayment.status == 'pending',
        ).order_by(RobokassaPayment.id.desc())
    )).scalars().first()
    if existing and existing.amount_kopeks == amount_kopeks and existing.order_snapshot == snapshot:
        if existing.payment_url:
            return existing
        raise RobokassaError('Invoice creation needs reconciliation before retry')

    payment = RobokassaPayment(
        user_id=user_id,
        subscription_id=subscription_id,
        amount_kopeks=amount_kopeks,
        order_snapshot=snapshot,
        status='pending',
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    amount = (Decimal(amount_kopeks) / 100).quantize(Decimal('0.00'))
    payload: dict[str, Any] = {
        'MerchantLogin': settings.ROBOKASSA_MERCHANT_LOGIN,
        'InvId': payment.id,
        'InvoiceType': 'OneTime',
        'OutSum': float(amount),
        'Culture': 'ru',
        'Description': f'VIPERR VPN — подписка на {period_days} дней',
        'InvoiceItems': [{
            'Name': f'Подписка VIPERR VPN на {period_days} дней',
            'Quantity': 1,
            'Cost': float(amount),
            'Tax': 'none',
            'PaymentMethod': 'full_payment',
            'PaymentObject': 'service',
        }],
        'Aliases': ['SBP'],
    }
    if settings.ROBOKASSA_TEST_MODE:
        payload['AdditionalParameters'] = {'IsTest': '1'}

    token = make_invoice_jwt(payload, merchant_login=settings.ROBOKASSA_MERCHANT_LOGIN, password1=_password1())
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
            response = await client.post(CREATE_INVOICE_URL, json=token, headers={'Content-Type': 'application/json'})
            response.raise_for_status()
            body = response.json()
        if isinstance(body, dict) and body.get('isSuccess') is False:
            payment.status = 'failed'
            raise RobokassaError('Robokassa rejected the invoice')
        if not _valid_invoice_response(body, payment.id):
            raise RobokassaError('Robokassa returned an invalid invoice response')
    except (httpx.HTTPError, ValueError, KeyError) as error:
        # The request may have reached Robokassa before the response was lost.
        # Keep this invoice payable by a valid ResultURL and block a duplicate retry.
        await db.commit()
        logger.warning('Robokassa invoice creation outcome unknown', payment_id=payment.id, error_type=type(error).__name__)
        raise RobokassaError('Robokassa invoice creation outcome needs reconciliation') from error
    except RobokassaError:
        await db.commit()
        raise

    payment.payment_url = body['url']
    await db.commit()
    await db.refresh(payment)
    return payment


async def process_result_callback(db: AsyncSession, form: dict[str, str], bot) -> bool:
    """Verify ResultURL and activate the exact pending subscription once."""
    invoice_id = form.get('InvId', '') or form.get('InvID', '')
    if not invoice_id.isdigit() or not result_signature_valid(form, _password2()):
        return False
    amount_kopeks = _amount_kopeks(form.get('OutSum', ''))
    if amount_kopeks is None:
        return False

    payment = (await db.execute(
        select(RobokassaPayment).where(RobokassaPayment.id == int(invoice_id)).with_for_update()
    )).scalar_one_or_none()
    if not payment:
        return False
    if payment.status in ('order_changed', 'duplicate_paid', 'manual_review'):
        return payment.amount_kopeks == amount_kopeks
    if payment.status == 'paid':
        return payment.amount_kopeks == amount_kopeks
    if payment.status != 'pending' or payment.amount_kopeks != amount_kopeks:
        return False

    subscription = (await db.execute(
        select(Subscription)
        .where(
            Subscription.id == payment.subscription_id,
            Subscription.user_id == payment.user_id,
            Subscription.status == SubscriptionStatus.PENDING.value,
        )
        .with_for_update()
    )).scalar_one_or_none()
    user = (await db.execute(select(User).where(User.id == payment.user_id).with_for_update())).scalar_one_or_none()
    if not subscription or not user:
        # A second invoice for the same order may have been paid after the first
        # one activated it. Acknowledge the callback but never grant twice.
        if user and subscription is None:
            paid_subscription = await db.get(Subscription, payment.subscription_id)
            if (
                paid_subscription
                and paid_subscription.user_id == user.id
                and paid_subscription.status == SubscriptionStatus.ACTIVE.value
            ):
                payment.status = 'duplicate_paid'
                payment.paid_at = datetime.now(UTC)
                payment.callback_payload = {'InvId': invoice_id, 'OutSum': form.get('OutSum'), 'duplicate': True}
                await db.commit()
                logger.error('Robokassa duplicate payment requires manual review', payment_id=payment.id)
                return True
        payment.status = 'manual_review'
        payment.paid_at = datetime.now(UTC)
        payment.callback_payload = {'InvId': invoice_id, 'OutSum': form.get('OutSum'), 'missing_order': True}
        await db.commit()
        logger.error('Robokassa paid order cannot be fulfilled; manual review required', payment_id=payment.id)
        return True

    if payment.order_snapshot != _subscription_snapshot(subscription):
        payment.status = 'order_changed'
        payment.paid_at = datetime.now(UTC)
        payment.callback_payload = {'InvId': invoice_id, 'OutSum': form.get('OutSum'), 'order_changed': True}
        await db.commit()
        logger.error('Robokassa paid order changed; manual review required', payment_id=payment.id)
        return True

    now = datetime.now(UTC)
    previous_start = subscription.start_date or now
    duration = (subscription.end_date - previous_start) if subscription.end_date else None
    if not duration or duration.total_seconds() <= 0:
        return False
    subscription.status = SubscriptionStatus.ACTIVE.value
    subscription.is_trial = False
    subscription.start_date = now
    subscription.end_date = now + duration

    transaction = await create_transaction(
        db,
        user_id=user.id,
        type=TransactionType.SUBSCRIPTION_PAYMENT,
        amount_kopeks=payment.amount_kopeks,
        description='Оплата подписки через Robokassa',
        payment_method=PaymentMethod.ROBOKASSA,
        external_id=f'robokassa:{payment.id}',
        is_completed=True,
        commit=False,
    )
    payment.status = 'paid'
    payment.transaction_id = transaction.id
    payment.callback_payload = {
        'InvId': invoice_id,
        'OutSum': form.get('OutSum'),
        'PaymentMethod': form.get('PaymentMethod'),
        'IncCurrLabel': form.get('IncCurrLabel'),
    }
    payment.paid_at = now
    await db.commit()

    await emit_transaction_side_effects(
        db,
        transaction,
        amount_kopeks=payment.amount_kopeks,
        user_id=user.id,
        type=TransactionType.SUBSCRIPTION_PAYMENT,
        payment_method=PaymentMethod.ROBOKASSA,
        external_id=f'robokassa:{payment.id}',
        description='Оплата подписки через Robokassa',
    )

    try:
        from app.utils.promo_offer import consume_user_promo_offer

        await consume_user_promo_offer(db, user.id)
    except Exception as error:
        logger.warning('Robokassa promo offer consumption failed', user_id=user.id, error_type=type(error).__name__)

    panel_ready = False
    try:
        from app.services.subscription_service import SubscriptionService

        panel_ready = await SubscriptionService().create_remnawave_user(db, subscription) is not None
        if not panel_ready:
            raise RobokassaError('Remnawave did not confirm user creation')
    except Exception as error:
        logger.exception('Robokassa subscription panel sync failed', subscription_id=subscription.id, error=error)
        try:
            from app.services.remnawave_retry_queue import remnawave_retry_queue

            remnawave_retry_queue.enqueue(subscription_id=subscription.id, user_id=user.id, action='create')
        except Exception:
            logger.exception('Robokassa subscription retry enqueue failed', subscription_id=subscription.id)

    try:
        if user.telegram_id and settings.is_notifications_enabled():
            await bot.send_message(
                chat_id=user.telegram_id,
                text=(
                    (
                        '✅ <b>Подписка успешно активирована!</b>\n\n'
                        f'📅 Период: {duration.days} дней\n'
                        f'💳 Оплата: {settings.format_price(payment.amount_kopeks)} (Robokassa)\n\n'
                        'Откройте раздел «Моя подписка», чтобы подключиться.'
                    ) if panel_ready else (
                        '✅ Оплата получена. Подключение готовится; если оно не появится, обратитесь в поддержку.'
                    )
                ),
                parse_mode='HTML',
            )
    except Exception as error:
        logger.warning('Robokassa user notification failed', user_id=user.id, error_type=type(error).__name__)

    try:
        from app.services.admin_notification_service import AdminNotificationService

        await AdminNotificationService(bot).send_subscription_purchase_notification(
            db,
            user,
            subscription,
            transaction,
            duration.days,
            amount_kopeks=payment.amount_kopeks,
            purchase_type='first_purchase',
        )
    except Exception as error:
        logger.warning('Robokassa admin notification failed', error_type=type(error).__name__)

    return True
