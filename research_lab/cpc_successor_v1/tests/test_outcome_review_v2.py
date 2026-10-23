import copy
import json
from pathlib import Path
import tempfile
import unittest

from research_lab.cpc_successor_v1.outcome_review_v2 import FIVE, label_path, number, read_audit, canonical, sha

CLOSE = 1790972099999

def candidate(side='long'):
    return dict(symbol='ARPAUSDT', side=side, close_time=CLOSE, joined_at_ms=CLOSE+5500,
                entry=100, stop=99 if side=='long' else 101,
                target=102 if side=='long' else 98)

def receipt(index, *, low=99.5, high=100.5, origin='LIVE_WS_CLOSED_EVENT'):
    end=CLOSE+index*FIVE
    return dict(symbol='ARPAUSDT', timeframe='5m', market_environment='binance_usdm_public',
                closed=True, receipt_origin=origin, open_time=end-FIVE+1,
                close_time=end, received_at_ms=end+300, open=100,close=100,low=low,high=high)

def rows(*values):
    return {('ARPAUSDT',v['close_time']):v for v in values}

class OutcomeReviewTests(unittest.TestCase):
    def test_long_and_short_target_after_admission(self):
        for side in ('long','short'):
            with self.subTest(side=side):
                second=receipt(2, high=102.5) if side=='long' else receipt(2,low=97.5)
                r=label_path(candidate(side),rows(receipt(1),second),as_of_ms=CLOSE+3*FIVE)
                self.assertEqual(r['state'],'TARGET_TOUCH_FIRST')
                self.assertFalse(r['fill_proven']); self.assertFalse(r['economic_validation'])

    def test_long_and_short_stop(self):
        for side in ('long','short'):
            second=receipt(2,low=98.5) if side=='long' else receipt(2,high=101.5)
            r=label_path(candidate(side),rows(receipt(1),second),as_of_ms=CLOSE+3*FIVE)
            self.assertEqual(r['state'],'STOP_TOUCH_FIRST')

    def test_first_partial_bar_not_called_win_or_loss(self):
        for first in (receipt(1,high=103),receipt(1,low=98),receipt(1,low=98,high=103)):
            r=label_path(candidate(),rows(first),as_of_ms=CLOSE+2*FIVE)
            self.assertEqual(r['state'],'FIRST_PARTIAL_BAR_TOUCH_AMBIGUOUS')
            self.assertEqual(r['confirmed_post_join_mfe_r'],0)

    def test_same_bar_no_ordering_invention(self):
        r=label_path(candidate(),rows(receipt(1),receipt(2,low=98,high=103)),as_of_ms=CLOSE+3*FIVE)
        self.assertEqual(r['state'],'SAME_BAR_STOP_TARGET_AMBIGUOUS')

    def test_gap_does_not_skip_to_later_win(self):
        r=label_path(candidate(),rows(receipt(1),receipt(3,high=103)),as_of_ms=CLOSE+4*FIVE)
        self.assertEqual(r['state'],'SOURCE_GAP')
        self.assertEqual(r['missing_close_time'],CLOSE+2*FIVE)

    def test_pending_not_a_failure_or_zero_return(self):
        r=label_path(candidate(),rows(receipt(1)),as_of_ms=CLOSE+FIVE+301)
        self.assertEqual(r['state'],'PENDING_CLOSED_BAR')
        self.assertNotIn('net_r',r)

    def test_conflicting_receipts_do_not_produce_results(self):
        first=receipt(1); first['conflict']=True
        r=label_path(candidate(),rows(first),as_of_ms=CLOSE+2*FIVE)
        self.assertEqual(r['state'],'CONFLICTING_SOURCE')

    def test_rest_or_future_receipt_not_accepted(self):
        for first in (receipt(1,origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'),
                      dict(receipt(1),received_at_ms=CLOSE+4*FIVE)):
            r=label_path(candidate(),rows(first),as_of_ms=CLOSE+2*FIVE)
            self.assertEqual(r['state'],'INVALID_SOURCE')

    def test_exact_expiry_boundary_rejected(self):
        for changes in ({'joined_at_ms':CLOSE+15_000},{'side':'buy'},{'stop':101}, {'entry':True}):
            with self.assertRaises(ValueError):
                label_path(dict(candidate(),**changes),{},as_of_ms=CLOSE+2*FIVE)

    def test_no_touch_window_is_not_fabricated_time_exit(self):
        observations=rows(*(receipt(i) for i in range(1,289)))
        r=label_path(candidate(),observations,as_of_ms=CLOSE+289*FIVE)
        self.assertEqual(r['state'],'NO_TOUCH_24H_CLOSED_BAR_WINDOW')
        self.assertTrue(r['exact_time_exit_unobserved'])
        self.assertNotIn('exit_price',r)

    def test_inputs_immutable(self):
        c=candidate(); source=rows(receipt(1),receipt(2,high=103)); before=copy.deepcopy((c,source))
        label_path(c,source,as_of_ms=CLOSE+3*FIVE)
        self.assertEqual((c,source),before)

    def test_numeric_quality(self):
        for value in (True,float('nan'),float('inf'),0,-1,{},'x'):
            with self.assertRaises((ValueError,TypeError)):
                number(value)

    def audit_file(self, folder, *, corrupt=False, authority='NONE', changed_policy=False):
        base=Path(folder)/'data_lake/cpc_successor/entry_v2_pilot/date=2026-10-02'
        base.mkdir(parents=True)
        rows_=[dict(kind='PILOT_STARTED',recorded_at_ms=CLOSE-1000,
                    policy_sha256='a'*64,entry_policy_sha256='b'*64),
               dict(kind='LIVE_CLOSED_RECEIPT',receipt=receipt(1),
                    policy_sha256='c'*64 if changed_policy else 'a'*64)]
        previous=None; raw=[]
        for row in rows_:
            row.update(previous_record_sha256=previous,runtime_authority=authority,
                       execution_authority='NONE',eligible_for_execution=False)
            previous=sha(canonical(row));row['record_sha256']=previous
            raw.append(canonical(row))
        if corrupt: raw[-1]=raw[-1].replace(b'LIVE_CLOSED_RECEIPT',b'BROKEN_KIND')
        (base/'events.jsonl').write_bytes(b'\n'.join(raw)+b'\n')

    def test_read_verified_fixed_prefix(self):
        with tempfile.TemporaryDirectory() as folder:
            self.audit_file(folder)
            candidates_,receipts_,sources,_,count=read_audit(Path(folder))
            self.assertEqual(count,2);self.assertEqual(len(receipts_),1)
            self.assertEqual(candidates_,[]);self.assertEqual(len(sources),1)

    def test_corrupt_audit_not_silently_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            self.audit_file(folder,corrupt=True)
            with self.assertRaisesRegex(ValueError,'audit_chain_mismatch'):
                read_audit(Path(folder))

    def test_authority_or_policy_drift_rejected(self):
        for changes in ({'authority':'DEMO_EXECUTE'},{'changed_policy':True}):
            with tempfile.TemporaryDirectory() as folder:
                self.audit_file(folder,**changes)
                with self.assertRaises(ValueError):read_audit(Path(folder))

if __name__=='__main__': unittest.main()
