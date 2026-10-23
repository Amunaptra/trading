import copy
import unittest
from tools.verify_successor_history_checkpoint_restart import preflight


class CheckpointRestartPreflightTests(unittest.TestCase):
    def test_fresh_saved_cache_safe_boundary_is_required(self):
        now=30000000+60000
        source=dict(generated_at_ms=now,connected=True,subscription_acknowledged=True,
                    history_checkpoint=dict(saved_symbols=10))
        preflight(source,at_ms=now)
        for key,value in [('connected',False),('subscription_acknowledged',False),
                          ('generated_at_ms',now-20001),('history_checkpoint',{})]:
            invalid=copy.deepcopy(source);invalid[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):preflight(invalid,at_ms=now)

    def test_close_hot_window_and_insufficient_restart_time_rejected(self):
        for offset in (0,24999,200000,299999):
            now=30000000+offset
            source=dict(generated_at_ms=now,connected=True,subscription_acknowledged=True,
                        history_checkpoint=dict(saved_symbols=10))
            with self.subTest(offset=offset),self.assertRaises(ValueError):preflight(source,at_ms=now)

    def test_future_source_snapshot_rejected(self):
        now=30000000+60000
        source=dict(generated_at_ms=now+1,connected=True,subscription_acknowledged=True,
                    history_checkpoint=dict(saved_symbols=10))
        with self.assertRaises(ValueError):preflight(source,at_ms=now)


if __name__=='__main__':unittest.main()
