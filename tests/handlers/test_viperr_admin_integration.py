import inspect
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.config import settings
from app.services.system_settings_service import bot_configuration_service as svc
from app.handlers.admin import pricing, blacklist, bot_configuration
from app.services.admin_notification_service import AdminNotificationService, NotificationCategory
from app.services.payment_verification_service import _fetch_platega_payments


def test_optional_settings_keep_numeric_type():
    assert svc._normalize_type(int | None) == (int, True)
    assert svc.get_definition('ADMIN_NOTIFICATIONS_TOPIC_ID').python_type is int
    assert svc.parse_user_value('ADMIN_NOTIFICATIONS_TOPIC_ID', '123') == 123
    assert svc.parse_user_value('ADMIN_NOTIFICATIONS_TOPIC_ID', 'none') is None


def test_existing_notification_service_observes_admin_changes(monkeypatch):
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_ENABLED', False)
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_CHAT_ID', None)
    service = AdminNotificationService(AsyncMock())
    assert service._is_enabled() is False
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_ENABLED', True)
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_CHAT_ID', '-10042')
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_BALANCE_TOPIC_ID', 123)
    monkeypatch.setattr(settings, 'ADMIN_NOTIFICATIONS_BALANCE_ENABLED', False)
    assert service._is_enabled() is True
    assert service.chat_id == '-10042'
    assert service._resolve_topic_id(NotificationCategory.BALANCE) == 123
    assert service.category_enabled[NotificationCategory.BALANCE] is False


@pytest.mark.asyncio
async def test_pricing_reads_tariff_not_classic_defaults(monkeypatch):
    tariff = SimpleNamespace(id=1, name='VIPERR VPN', is_active=True, is_daily=False,
                             device_limit=3, traffic_limit_gb=0, period_prices={'30':19900,'90':44900,'360':149900})
    monkeypatch.setattr(pricing, 'get_all_tariffs', AsyncMock(return_value=[tariff]))
    text, keyboard = await pricing._build_tariff_pricing(AsyncMock(), 'ru')
    assert '199' in text and '449' in text and '1499' in text.replace(' ', '')
    assert '990' not in text
    callbacks = [b.callback_data for row in keyboard.inline_keyboard for b in row]
    assert 'admin_pricing_tariff_edit:1:30' in callbacks
    assert all(not c.startswith('admin_pricing_edit:') for c in callbacks)


@pytest.mark.asyncio
async def test_price_edit_updates_only_selected_tariff_period(monkeypatch):
    monkeypatch.setattr(settings, 'SALES_MODE', 'tariffs')
    tariff = SimpleNamespace(id=1, period_prices={'30':19900,'90':44900,'360':149900})
    monkeypatch.setattr(pricing, 'get_tariff_by_id', AsyncMock(return_value=tariff))
    updater = AsyncMock()
    monkeypatch.setattr(pricing, 'update_tariff', updater)
    monkeypatch.setattr(pricing, 'load_period_prices_from_db', AsyncMock())
    monkeypatch.setattr(pricing, '_build_tariff_pricing', AsyncMock(return_value=('prices',None)))
    config_write = AsyncMock()
    monkeypatch.setattr(svc, 'set_value', config_write)
    data={'pricing_key':'PRICE_30_DAYS','pricing_mode':'price','pricing_tariff_id':1,
          'pricing_days':'30','pricing_original_price':19900}
    state=SimpleNamespace(get_data=AsyncMock(return_value=data),clear=AsyncMock())
    message=SimpleNamespace(text='209',answer=AsyncMock())
    db=AsyncMock()
    await pricing.process_pricing_input(message,state,SimpleNamespace(language='ru'),db)
    updater.assert_awaited_once_with(db,tariff,period_prices={'30':20900,'90':44900,'360':149900})
    config_write.assert_not_awaited()


@pytest.mark.asyncio
async def test_stale_price_edit_cannot_overwrite_new_value(monkeypatch):
    monkeypatch.setattr(settings, 'SALES_MODE', 'tariffs')
    monkeypatch.setattr(pricing, 'get_tariff_by_id', AsyncMock(return_value=SimpleNamespace(period_prices={'30':20900})))
    updater=AsyncMock();monkeypatch.setattr(pricing,'update_tariff',updater)
    data={'pricing_key':'PRICE_30_DAYS','pricing_tariff_id':1,'pricing_days':'30','pricing_original_price':19900}
    state=SimpleNamespace(get_data=AsyncMock(return_value=data),clear=AsyncMock())
    await pricing.process_pricing_input(SimpleNamespace(text='219',answer=AsyncMock()),state,SimpleNamespace(language='ru'),AsyncMock())
    updater.assert_not_awaited()


@pytest.mark.asyncio
async def test_blacklist_toggle_really_saves(monkeypatch):
    monkeypatch.setattr(settings,'BLACKLIST_CHECK_ENABLED',False)
    monkeypatch.setattr(svc,'_env_override_keys',set())
    writer=AsyncMock();monkeypatch.setattr(svc,'set_value',writer)
    callback=SimpleNamespace(answer=AsyncMock(),message=SimpleNamespace(edit_text=AsyncMock()))
    db=AsyncMock()
    await inspect.unwrap(blacklist.toggle_blacklist)(callback,None,None,db)
    writer.assert_awaited_once_with(db,'BLACKLIST_CHECK_ENABLED',True)


@pytest.mark.asyncio
async def test_history_includes_paid_platega_payment(monkeypatch):
    payment=SimpleNamespace(id=1,is_paid=True,status='CONFIRMED',platega_transaction_id='test-transaction',
         correlation_id=None,amount_kopeks=1000,created_at=datetime.now(UTC),user=SimpleNamespace(id=1))
    result=SimpleNamespace(scalars=lambda:SimpleNamespace(all=lambda:[payment]))
    db=SimpleNamespace(execute=AsyncMock(return_value=result))
    assert await _fetch_platega_payments(db,datetime.now(UTC)) == []
    history=await _fetch_platega_payments(db,datetime.now(UTC),include_completed=True)
    assert len(history)==1 and history[0].is_paid and history[0].amount_kopeks==1000


def test_setting_value_and_example_are_safe_telegram_html(monkeypatch):
    monkeypatch.setattr(settings,'SUPPORT_USERNAME','user<test>&value')
    text=bot_configuration._render_setting_text('SUPPORT_USERNAME')
    assert 'user&lt;test&gt;&amp;value' in text
    assert '<test>' not in text
