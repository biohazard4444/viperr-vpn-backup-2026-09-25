"""Payment-critical unit tests for the ELPLAT wire protocol."""

import hashlib
import unittest

from app.services.elplat_service import (
    ElplatClient,
    ElplatCredentials,
    callback_matches_order,
    create_qr_hash,
    valid_qr_data,
)


class RecordingClient(ElplatClient):
    def __init__(self, credentials, response):
        super().__init__(credentials)
        self.response = response
        self.sent = None

    async def _post(self, payload):
        self.sent = payload
        return self.response


class ElplatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.credentials = ElplatCredentials('merchant', 'private', '430')

    def test_hash_field_order_includes_optional_empty_fields(self):
        actual = create_qr_hash(
            self.credentials,
            callback='https://example.org/elplat/callback/a',
            amount_kopeks=12345,
            payment_purpose='VIPERR order a',
        )
        expected = hashlib.md5(
            b'merchantprivatehttps://example.org/elplat/callback/a02RUB43012345VIPERR order a'
        ).hexdigest()
        self.assertEqual(actual, expected)

    async def test_create_qr_uses_dynamic_type_and_kopecks(self):
        client = RecordingClient(self.credentials, {
            'status': True,
            'qrcId': 'AD123456',
            'qrData': 'https://qr.nspk.ru/AD123456?type=02',
        })
        result = await client.create_dynamic_qr(
            callback='https://example.org/elplat/callback/a',
            amount_kopeks=12345,
            payment_purpose='VIPERR order a',
        )
        self.assertEqual(result[0], 'AD123456')
        self.assertEqual(client.sent['qrcType'], '02')
        self.assertEqual(client.sent['amount'], '12345')
        self.assertEqual(client.sent['hashId'], create_qr_hash(
            self.credentials,
            callback='https://example.org/elplat/callback/a',
            amount_kopeks=12345,
            payment_purpose='VIPERR order a',
        ))

    async def test_get_pay_requires_success_status(self):
        client = RecordingClient(self.credentials, {'status': True, 'trxStatus': 'ACWP', 'ebl27': 'payment-1'})
        status, payment_id = await client.get_payment_status('AD123456')
        self.assertEqual((status, payment_id), ('ACWP', 'payment-1'))
        self.assertEqual(client.sent['type'], 'getPay')

    def test_callback_rejects_wrong_amount_qr_and_organisation(self):
        valid = {'payStatus': 1, 'qrcId': 'AD123', 'allAmount': '10000', 'orgId': '430', 'type': 'AD'}
        self.assertTrue(callback_matches_order(valid, qrc_id='AD123', amount_kopeks=10000, org_id='430'))
        for key, replacement in [('allAmount', '10001'), ('qrcId', 'AD999'), ('orgId', '999'), ('type', 'AS')]:
            altered = {**valid, key: replacement}
            self.assertFalse(callback_matches_order(altered, qrc_id='AD123', amount_kopeks=10000, org_id='430'))

    def test_rejects_non_nspk_payment_link(self):
        self.assertTrue(valid_qr_data('https://qr.nspk.ru/AD123?type=02'))
        self.assertFalse(valid_qr_data('https://qr.nspk.ru.evil.example/AD123'))
        self.assertFalse(valid_qr_data('http://qr.nspk.ru/AD123'))


if __name__ == '__main__':
    unittest.main()
