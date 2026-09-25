"""Small client for НКО ЭЛПЛАТ dynamic SBP QR payments.

The bank sends an unsigned callback. A caller must match it to a stored order,
check amount and organisation, and confirm ACWP with getPay before crediting.
Credentials are supplied by runtime configuration and are never logged.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from time import monotonic
from urllib.parse import urlparse

import httpx


TEST_GATEWAY = 'http://sbpekvtest.el-plat.ru'
PRODUCTION_GATEWAY = 'https://sbpekv.el-plat.ru'
_STATUS_LOCK = asyncio.Lock()
_LAST_STATUS_REQUEST = 0.0


class ElplatError(RuntimeError):
    """A request failed or the provider returned an unusable result."""


@dataclass(frozen=True)
class ElplatCredentials:
    login: str
    password: str
    org_id: str
    gateway: str = TEST_GATEWAY

    def validate(self) -> None:
        if not all((self.login, self.password, self.org_id)):
            raise ElplatError('ELPLAT credentials are incomplete')
        if not self.org_id.isdigit():
            raise ElplatError('ELPLAT orgId must be numeric')
        if self.gateway not in {TEST_GATEWAY, PRODUCTION_GATEWAY, 'https://sbpekv2.el-plat.ru'}:
            raise ElplatError('Unrecognized ELPLAT gateway')


def md5_fields(*values: str) -> str:
    return hashlib.md5(''.join(values).encode('utf-8')).hexdigest()


def create_qr_hash(
    credentials: ElplatCredentials,
    *,
    callback: str,
    amount_kopeks: int,
    payment_purpose: str,
    email: str = '',
    redirect_url: str = '',
) -> str:
    """Hash fields in the exact order required by section 3.2 of the API."""
    return md5_fields(
        credentials.login,
        credentials.password,
        callback,
        '02',
        'RUB',
        credentials.org_id,
        str(amount_kopeks),
        payment_purpose,
        email,
        redirect_url,
        '',  # subscriptionPurpose: not used for one-off top-ups
    )


def valid_qr_data(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == 'https' and parsed.hostname == 'qr.nspk.ru' and bool(parsed.path.strip('/'))


def callback_matches_order(payload: dict, *, qrc_id: str, amount_kopeks: int, org_id: str) -> bool:
    """Reject unrelated, partial and amount-mismatched callbacks before getPay."""
    return (
        payload.get('payStatus') == 1
        and payload.get('qrcId') == qrc_id
        and str(payload.get('orgId', '')) == org_id
        and str(payload.get('allAmount', '')) == str(amount_kopeks)
        and payload.get('type') == 'AD'
    )


class ElplatClient:
    def __init__(self, credentials: ElplatCredentials, *, timeout: float = 10.0):
        credentials.validate()
        self.credentials = credentials
        self.timeout = timeout

    async def _post(self, payload: dict) -> dict:
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(self.credentials.gateway, json=payload)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ElplatError('ELPLAT request failed') from error
        if not isinstance(data, dict) or data.get('code') != 0 or not isinstance(data.get('info'), dict):
            raise ElplatError('ELPLAT returned an unexpected response')
        return data['info']

    async def create_dynamic_qr(
        self,
        *,
        callback: str,
        amount_kopeks: int,
        payment_purpose: str,
        ttl_minutes: int = 20,
        email: str = '',
        redirect_url: str = '',
    ) -> tuple[str, str]:
        if not callback.startswith('https://'):
            raise ElplatError('ELPLAT callback must be HTTPS')
        if amount_kopeks <= 0 or not 5 <= ttl_minutes <= 129600:
            raise ElplatError('Invalid QR amount or TTL')
        if not payment_purpose or len(payment_purpose) > 140:
            raise ElplatError('Invalid payment purpose')

        payload = {
            'type': 'createQr',
            'login': self.credentials.login,
            'callback': callback,
            'qrcType': '02',
            'currency': 'RUB',
            'orgId': self.credentials.org_id,
            'amount': str(amount_kopeks),
            'paymentPurpose': payment_purpose,
            'qrTtl': ttl_minutes,
            'hashId': create_qr_hash(
                self.credentials,
                callback=callback,
                amount_kopeks=amount_kopeks,
                payment_purpose=payment_purpose,
                email=email,
                redirect_url=redirect_url,
            ),
        }
        if email:
            payload['email'] = email
        if redirect_url:
            payload['redirectUrl'] = redirect_url

        info = await self._post(payload)
        qrc_id, qr_data = info.get('qrcId'), info.get('qrData')
        if info.get('status') is not True or not isinstance(qrc_id, str) or not isinstance(qr_data, str):
            raise ElplatError('ELPLAT did not create a dynamic QR')
        if not qrc_id.startswith('AD') or not valid_qr_data(qr_data):
            raise ElplatError('ELPLAT returned invalid QR data')
        return qrc_id, qr_data

    async def get_payment_status(self, qrc_id: str) -> tuple[str, str | None]:
        if not qrc_id.startswith('AD'):
            raise ElplatError('Invalid dynamic QR identifier')
        global _LAST_STATUS_REQUEST
        async with _STATUS_LOCK:
            await asyncio.sleep(max(0, 0.55 - (monotonic() - _LAST_STATUS_REQUEST)))
            _LAST_STATUS_REQUEST = monotonic()
            info = await self._post({
                'type': 'getPay',
                'login': self.credentials.login,
                'qrcId': qrc_id,
                'hashId': md5_fields(self.credentials.login, self.credentials.password, qrc_id),
            })
        if info.get('status') is not True:
            raise ElplatError('ELPLAT could not determine payment status')
        status = info.get('trxStatus')
        if status not in {'NTST', 'RCVD', 'ACWP', 'RJCT'}:
            raise ElplatError('ELPLAT returned unknown transaction status')
        ebl27 = info.get('ebl27')
        return status, str(ebl27) if ebl27 else None
