from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.audit_successor_positioning_availability import measure,read_prefixes,canonical


def fixture():
    row=dict(candidate='c',symbol='X',side='long',outcome='stop',pattern=dict(as_of_ms=3600001),context=dict(receipt_cutoff_ms=3000000))
    obs=[dict(symbol='X',period_end_ms=t,received_at_ms=t+1,sum_open_interest='100',sum_open_interest_value='1000') for t in range(1800000,3600001,300000)]
    return row,obs


class PositioningAvailabilityTests(unittest.TestCase):
    def test_future_backfill_cannot_become_original_oi(self):
        r,obs=fixture();obs[-1]['received_at_ms']=5000000
        result=measure(r,obs)
        self.assertEqual(result['latest_point_ms'],3300000)
        self.assertEqual(result['state'],'GAP_OR_CONFLICT')

    def test_quantity_unchanged_with_value_growth_not_called_new_positions(self):
        r,obs=fixture();obs[-1]['sum_open_interest_value']='1100'
        result=measure(r,obs)
        self.assertEqual(result['oi_quantity_change_30m'],'0')
        self.assertEqual(result['oi_value_change_30m'],'0.1')
        self.assertTrue(result['all_selected_received_before_source'])

    def test_missing_and_conflict_not_forward_filled(self):
        r,obs=fixture();obs.pop(2)
        self.assertEqual(measure(r,obs)['state'],'GAP_OR_CONFLICT')
        r,obs=fixture();obs.append(dict(obs[-1],sum_open_interest='101'))
        self.assertEqual(measure(r,obs)['conflicts'],[3600000])

    def test_foreign_and_absent_not_zero(self):
        r,obs=fixture();obs[0]['symbol']='Y'
        with self.assertRaises(ValueError):measure(r,obs)
        self.assertEqual(measure(r,[])['state'],'NO_CAUSAL_OI_RECEIPT')

    def make_source(self,root,day,previous):
        r=dict(symbol='X',schema_version='BinanceUsdmOpenInterest5mV1',market_environment='binance_usdm_public',
            period='5m',period_end_ms=300000,requested_at_ms=300001,received_at_ms=300002,
            sum_open_interest='100',sum_open_interest_value='1000',previous_record_sha256=previous)
        digest=hashlib.sha256(canonical(r)).hexdigest();r['record_sha256']=digest
        path=Path(root)/('date='+day)/'observations.jsonl';path.parent.mkdir();path.write_bytes(canonical(r)+b'\n')
        return path,digest

    def test_two_day_chain_and_current_partial_suffix_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            p,h=self.make_source(d,'2026-10-11','prior');q,_=self.make_source(d,'2026-10-12',h)
            q.write_bytes(q.read_bytes()+b'partial')
            obs,proof=read_prefixes(Path(d),('2026-10-11','2026-10-12'),{'X'})
            self.assertEqual(len(obs['X']),2);self.assertEqual(proof['files'][1]['unsealed_suffix_bytes'],7)
            self.assertFalse(proof['owner_durable_head_available'])

    def test_closed_day_torn_suffix_and_valid_but_wrong_chain_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p,h=self.make_source(d,'2026-10-11','prior');q,_=self.make_source(d,'2026-10-12','wrong')
            with self.assertRaisesRegex(ValueError,'chain_gap'):read_prefixes(Path(d),('2026-10-11','2026-10-12'),{'X'})
            p.write_bytes(p.read_bytes()+b'partial')
            with self.assertRaisesRegex(ValueError,'closed_day'):read_prefixes(Path(d),('2026-10-11','2026-10-12'),{'X'})


if __name__=='__main__':unittest.main()
