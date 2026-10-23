import unittest
from execution_layer_v4.telemetry_audit_once import successor_health


class SuccessorTelemetryAuditTests(unittest.TestCase):
    def health(self,consumer=None,lifecycle=None):
        activation=dict(environment='binance_futures_demo',orders_enabled=True)
        c=dict(execution_authority='V4_DEMO_SUCCESSOR_V2',generated_at_ms=1791297000000,
               orders_enabled=True,state='ACTIVE_DEMO',latest_result=None)
        life=dict(updated_at='2026-10-06T14:30:00Z',positions=[],
                  exchange_status={name:dict(ok=True) for name in ['position_risk','open_orders','open_algo_orders']})
        if consumer:c.update(consumer)
        if lifecycle:life.update(lifecycle)
        return successor_health(activation,c,life,now_ms=1791297000000)

    def test_no_candidate_and_enabled_demo_are_not_health_failures(self):
        self.assertTrue(self.health()['healthy'])
        self.assertFalse(self.health()['economic_validation'])

    def test_stale_consumer_is_not_hidden(self):
        self.assertIn('successor_consumer_missing_stale_or_future',self.health(consumer=dict(generated_at_ms=1791296900000))['gaps'])

    def test_unmatched_open_position_is_unprotected(self):
        self.assertIn('open_position_without_verified_full_protection',self.health(lifecycle=dict(positions=[dict(position_open=True,state='UNMATCHED_EXCHANGE_POSITION')]))['gaps'])

    def test_read_failure_is_not_healthy_even_with_protection_snapshot(self):
        self.assertFalse(self.health(lifecycle=dict(exchange_status={}))['healthy'])

    def test_old_lifecycle_snapshot_reports_scheduling_gap(self):
        self.assertIn('lifecycle_missing_stale_or_future',self.health(lifecycle=dict(updated_at='2026-10-06T14:27:00Z'))['gaps'])

    def test_disabled_consumer_never_grants_readiness(self):
        self.assertFalse(self.health(consumer=dict(orders_enabled=False))['healthy'])


if __name__=='__main__':unittest.main()
