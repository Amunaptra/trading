import unittest
from tools.adapt_liquidation_forward_oi_legacy import response_time_valid,legacy_body_matches


class LegacyOIAdapterTests(unittest.TestCase):
    def test_period_can_close_while_request_is_in_flight(self):
        self.assertTrue(response_time_valid(300000,299900,300100))

    def test_event_not_known_before_response(self):
        self.assertFalse(response_time_valid(300000,299800,299900))

    def test_request_cannot_follow_receipt(self):
        self.assertFalse(response_time_valid(300000,300200,300100))

    def test_wrong_explicit_endpoint_is_not_legacy(self):
        self.assertFalse(legacy_body_matches({'endpoint':'wrong'},lambda *a,**k:{}))

    def test_entire_legacy_body_must_match_pinned_producer(self):
        body=dict(raw_payload={'symbol':'BTCUSDT'},requested_at_ms=1,received_at_ms=2,schema_version='old')
        row=dict(body,previous_record_sha256=None,record_sha256='test')
        self.assertTrue(legacy_body_matches(row,lambda *a,**k:body))

    def test_missing_endpoint_alone_is_not_provenance(self):
        body=dict(raw_payload={'symbol':'BTCUSDT'},requested_at_ms=1,received_at_ms=2,schema_version='old')
        row=dict(body,unexplained_extra_field=True)
        self.assertFalse(legacy_body_matches(row,lambda *a,**k:body))


if __name__=='__main__':unittest.main()
