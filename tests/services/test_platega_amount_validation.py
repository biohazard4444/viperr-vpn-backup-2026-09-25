from types import SimpleNamespace

from app.services.payment.platega import _payment_amount_and_currency_match


def test_platega_callback_requires_exact_order_amount_and_currency() -> None:
    order = SimpleNamespace(amount_kopeks=24_900, currency='RUB')

    assert _payment_amount_and_currency_match(order, {'amount': 249, 'currency': 'RUB'})
    assert _payment_amount_and_currency_match(order, {'paymentDetails': {'amount': 249.0, 'currency': 'RUB'}})
    assert not _payment_amount_and_currency_match(order, {'amount': 248, 'currency': 'RUB'})
    assert not _payment_amount_and_currency_match(order, {'amount': 249, 'currency': 'USD'})
    assert not _payment_amount_and_currency_match(order, {'amount': 249})
    assert not _payment_amount_and_currency_match(order, {'amount': 'NaN', 'currency': 'RUB'})
