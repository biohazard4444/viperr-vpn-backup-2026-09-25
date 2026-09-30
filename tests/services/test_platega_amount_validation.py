from types import SimpleNamespace

from app.services.payment.platega import _payment_amount_and_currency_match


def test_platega_callback_allows_provider_fee_only_for_new_orders() -> None:
    legacy_order = SimpleNamespace(amount_kopeks=24_900, currency='RUB', metadata_json={})
    new_order = SimpleNamespace(
        amount_kopeks=24_900,
        currency='RUB',
        metadata_json={'platega_allow_provider_fee_inclusive_amount': True},
    )

    assert _payment_amount_and_currency_match(legacy_order, {'amount': 249, 'currency': 'RUB'})
    assert _payment_amount_and_currency_match(
        legacy_order, {'paymentDetails': {'amount': 249.0, 'currency': 'RUB'}}
    )
    # The existing incident stays exact-match; the opted-in new-order path
    # accepts Platega's payer total with a fee but still rejects underpayment.
    assert not _payment_amount_and_currency_match(legacy_order, {'amount': 268.92, 'currency': 'RUB'})
    assert _payment_amount_and_currency_match(new_order, {'amount': 268.92, 'currency': 'RUB'})
    assert not _payment_amount_and_currency_match(new_order, {'amount': 248, 'currency': 'RUB'})
    assert not _payment_amount_and_currency_match(new_order, {'amount': 249, 'currency': 'USD'})
    assert not _payment_amount_and_currency_match(new_order, {'amount': 249})
    assert not _payment_amount_and_currency_match(new_order, {'amount': 'NaN', 'currency': 'RUB'})
