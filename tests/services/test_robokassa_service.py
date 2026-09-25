import base64
import hashlib
import hmac
import json

from app.services.robokassa_service import (
    _amount_kopeks,
    _subscription_snapshot,
    _valid_invoice_response,
    make_invoice_jwt,
    result_signature_valid,
)


def test_invoice_jwt_is_signed_with_merchant_login_and_password1():
    token = make_invoice_jwt(
        {'MerchantLogin': 'viperrvpn', 'InvId': 17, 'OutSum': '199.00'},
        merchant_login='viperrvpn',
        password1='test-secret',
    )
    header_part, payload_part, signature = token.split('.')
    header = json.loads(base64.urlsafe_b64decode(header_part + '=' * (-len(header_part) % 4)))
    payload = json.loads(base64.urlsafe_b64decode(payload_part + '=' * (-len(payload_part) % 4)))
    expected = hmac.new(
        b'viperrvpn:test-secret', f'{header_part}.{payload_part}'.encode('ascii'), hashlib.md5
    ).digest()

    assert header == {'typ': 'JWT', 'alg': 'MD5'}
    assert payload['InvId'] == 17
    assert signature == base64.urlsafe_b64encode(expected).decode('ascii').rstrip('=')


def test_result_signature_checks_sorted_shp_fields():
    form = {'OutSum': '199.00', 'InvId': '17', 'Shp_z': 'last', 'Shp_a': 'first'}
    signed = '199.00:17:password:Shp_a=first:Shp_z=last'
    form['SignatureValue'] = hashlib.md5(signed.encode()).hexdigest()

    assert result_signature_valid(form, 'password')
    assert not result_signature_valid({**form, 'OutSum': '198.00'}, 'password')
    assert not result_signature_valid(form, 'wrong-password')


def test_amount_parser_accepts_two_and_six_decimal_forms_but_rejects_subkopeks():
    assert _amount_kopeks('125.30') == 12530
    assert _amount_kopeks('125.300000') == 12530
    assert _amount_kopeks('0.001') is None
    assert _amount_kopeks('-1.00') is None
    assert _amount_kopeks('bad') is None


def test_invoice_response_must_match_our_order_and_robokassa_host():
    response = {
        'isSuccess': True,
        'id': 'invoice-uuid',
        'invId': 17,
        'url': 'https://auth.robokassa.ru/merchant/Invoice/abc',
    }
    assert _valid_invoice_response(response, 17)
    assert not _valid_invoice_response({**response, 'invId': 18}, 17)
    assert not _valid_invoice_response({**response, 'invId': '17'}, 17)
    assert not _valid_invoice_response({**response, 'url': 'https://auth.robokassa.ru.evil.example/pay'}, 17)
    assert not _valid_invoice_response({**response, 'isSuccess': False}, 17)


def test_subscription_snapshot_detects_changed_terms():
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    start = datetime(2026, 9, 23, tzinfo=UTC)
    subscription = SimpleNamespace(
        start_date=start,
        end_date=start + timedelta(days=30),
        device_limit=2,
        traffic_limit_gb=100,
        connected_squads=['squad-b', 'squad-a'],
    )
    original = _subscription_snapshot(subscription)
    subscription.connected_squads = ['squad-a', 'squad-b']
    assert _subscription_snapshot(subscription) == original
    subscription.device_limit = 3
    assert _subscription_snapshot(subscription) != original
