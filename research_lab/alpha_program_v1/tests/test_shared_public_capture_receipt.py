import unittest
from unittest.mock import patch

from research_lab.alpha_program_v1.shared_public_capture import (
    AioHttpTransport, KLINES_ENDPOINT,
)


class ReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def test_receipt_is_measured_after_body_decode(self):
        events = []

        class Reply:
            status = 200

            async def __aenter__(self):
                events.append('headers')
                return self

            async def __aexit__(self, *args):
                pass

            def raise_for_status(self):
                pass

            async def json(self):
                events.append('body')
                return [1]

        class Session:
            def get(self, *args, **kwargs):
                return Reply()

        def clock():
            events.append('clock')
            return 200 if 'body' in events else 100

        transport = AioHttpTransport()
        transport._session = Session()
        with patch('research_lab.alpha_program_v1.shared_public_capture.now_ms', clock):
            result = await transport.get_json(KLINES_ENDPOINT, {})
        self.assertEqual(events, ['clock', 'headers', 'body', 'clock'])
        self.assertEqual((result.requested_at_ms, result.received_at_ms), (100, 200))
        self.assertEqual(result.payload, [1])
