# Robokassa integration

The simple subscription flow creates a one-time Robokassa invoice restricted to SBP, sends its URL as a Telegram inline button, and activates the pending subscription only after a valid ResultURL notification. It does not implement recurring charges, balance top-ups, or other tariff purchase flows.

Deployed to the VPS on 2026-09-23 as `viperr/bedolaga-bot:robokassa-stage`. Database migration `0127` is applied, and Caddy proxies the public ResultURL to the bot. An invalidly signed POST returned HTTP 400 through public HTTPS; the old staging 503 is gone. The checkout switch is **disabled** in the bot runtime (`ROBOKASSA_ENABLED=false`), while the callback listener remains configured. No provider-confirmed test payment has succeeded yet. Do not treat SuccessURL as payment evidence.

The first live test order was rejected by Robokassa CreateInvoice with HTTP 200, `isSuccess=false`, `message="Некорректно составлен запрос"`. Minimal payloads, payloads with invoice items or SBP alias, and the swapped test key produced the same response. The rejected disposable user, subscription, and payment row were removed after verifying that no transaction existed. The Robokassa cabinet confirms MerchantLogin `viperrvpn`, MD5 for both normal and test payments, the configured ResultURL with POST, and the Success/Fail URLs with GET. It shows the shop status as **activation application submitted**, and its invoice page states that invoice creation requires an active shop. Robocheki SMZ is active for receipts, but no payment receipt exists yet. Wait for shop activation, then repeat the test invoice and verify a signed ResultURL, one database transaction, and the Remnawave subscription. Keep the public purchase button disabled until then.

## Runtime settings

Store credentials in the root-only runtime environment file, never in source control or Telegram messages:

```dotenv
ROBOKASSA_ENABLED=false
ROBOKASSA_MERCHANT_LOGIN=viperrvpn
ROBOKASSA_TEST_MODE=true
ROBOKASSA_TEST_PASSWORD1=<test password 1>
ROBOKASSA_TEST_PASSWORD2=<test password 2>
ROBOKASSA_PUBLIC_URL=https://viperrvpn.duckdns.org
ROBOKASSA_RESULT_PATH=/pay/robokassa/result
```

The shop's production passwords stay unset while testing. The setting `ROBOKASSA_TEST_MODE=true` signs `CreateInvoice` with test password 1 and verifies ResultURL with test password 2. It also sends `IsTest=1`.

## Robokassa shop settings

- Hash algorithm: MD5.
- Result URL: `https://viperrvpn.duckdns.org/pay/robokassa/result`, method POST.
- Success URL: `https://viperrvpn.duckdns.org/pay/robokassa/success`, method GET.
- Fail URL: `https://viperrvpn.duckdns.org/pay/robokassa/fail`, method GET.

The Result URL is the payment confirmation. Success/Fail URLs are only customer redirects and never activate a subscription. The public Caddy route already reverse proxies to the bot; a malformed notification is rejected with HTTP 400.

The callback must have a valid signature with password #2, the expected invoice ID and exact amount. The pending subscription's duration, device limit, traffic limit, and squads must still match the invoice snapshot. A changed order or a second paid invoice is recorded for manual review without another grant. Repeated valid callbacks for these paid states receive `OK{InvId}`. If `CreateInvoice` times out or returns an ambiguous response, leave the pending invoice available for a signed callback and reconcile it in Robokassa before issuing another link.

The invoice includes one service item with `Tax=none` and `PaymentMethod=full_payment`. Confirm the merchant's actual fiscalization setup for the self-employed NPD account and inspect the resulting test receipt before production. The applicable receipt arrangement depends on the shop contract and settings.

Telegram's current documentation requires Stars for digital goods and services sold inside bots and mini apps. Other VPN bots may show external payment buttons; that observation does not change the published platform rule. Decide the sales channel and its risk before public rollout.

After successful test and callback verification, production mode requires `ROBOKASSA_TEST_MODE=false`, production passwords 1 and 2, and a bot restart. Do this only after verifying the test payment end to end.
