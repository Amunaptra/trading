"""Claude-proposed pace change, supervisor deterministic regression checks."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from research_lab.alpha_program_v1 import liquidation_stabilization_forward_capture as m


class SchedulingTests(unittest.TestCase):
    def test_budget_and_nominal_age(self):
        self.assertLessEqual(int(300 / m.OI_REQUEST_PACE_SECONDS) + 1, m.OI_RATE_LIMIT_REQUESTS)
        # Assumed 30ms overhead and <=300s publication phase, NOT a live guarantee.
        self.assertLess(525 * (m.OI_REQUEST_PACE_SECONDS + .03) + 30 + 300, m.OI_STALE_SECONDS)

    def test_sequential_requests_obey_pace(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            cap=m.ForwardCapture(symbols=['BTCUSDT','ETHUSDT'], liquidation_root=root/'liq',
                coverage_root=root/'coverage',oi_root=root/'oi',status_path=root/'status.json')
            clock=[100.0]; starts=[]
            async def wait(seconds):
                clock[0]+=max(0,seconds)
                return False
            cap.wait_or_stop=wait
            class Response:
                status=200
                async def __aenter__(self): return self
                async def __aexit__(self,*args): return False
                def raise_for_status(self): pass
                async def json(self): return []
            class Session:
                def get(self,url):
                    starts.append(clock[0]); return Response()
            async def run():
                for _ in range(1001): await cap.fetch_oi(Session(),'BTCUSDT')
            with patch.object(m.time,'monotonic',side_effect=lambda:clock[0]):
                asyncio.run(run())
            self.assertEqual(cap.oi_requests,1001)
            self.assertGreater(starts[1000]-starts[0],300)
            for a,b in zip(starts,starts[1:]):
                self.assertAlmostEqual(b-a,m.OI_REQUEST_PACE_SECONDS)

    def test_stop_prevents_request(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            cap=m.ForwardCapture(symbols=['BTCUSDT'],liquidation_root=root/'liq',
                coverage_root=root/'cov',oi_root=root/'oi',status_path=root/'status.json')
            async def stopped(seconds): return True
            cap.wait_or_stop=stopped
            self.assertEqual(asyncio.run(cap.fetch_oi(None,'BTCUSDT')),0)
            self.assertEqual(cap.oi_requests,0)

if __name__=='__main__': unittest.main()
