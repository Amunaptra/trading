from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.analyze_successor_fresh_public_path import measure
from tools.read_successor_certified_spans import scan
from tools.read_successor_committed_window import canonical,digest


def fixture():
    row=dict(successor_candidate_id='x',symbol='X',side='long',outcome='stop')
    owner=dict(entry_order=dict(updateTime=6000,avgPrice='100'),original_stop_price='99',
        exit_progress=dict(exit_orders=[dict(updateTime=650000)]),protection_history=[
            dict(orderType='STOP_MARKET',clientAlgoId='v4stop_x',triggerPrice='99'),
            dict(orderType='TAKE_PROFIT_MARKET',clientAlgoId='v4tp_x',triggerPrice='102')])
    obs={i*300000+299999:[dict(open_time=i*300000,close_time=i*300000+299999,open='100',high='101',low='99.5',close='100')] for i in range(3)}
    return row,owner,obs


class FreshPublicPathTests(unittest.TestCase):
    def test_pre_entry_overlap_touch_not_claimed_within_trade(self):
        r,o,b=fixture();b[299999][0]['high']='103'
        result=measure(r,o,b)
        self.assertTrue(result['public_target_in_overlap_upper'])
        self.assertFalse(result['public_target_in_contained_block'])
        self.assertIsNone(result['first_public_target_close_point'])
        self.assertFalse(result['first_touch_order_verified'])

    def test_inside_trade_closed_stop_point_is_retained(self):
        r,o,b=fixture();b[599999][0].update(low='98',close='98.5')
        result=measure(r,o,b)
        self.assertTrue(result['public_stop_in_contained_block'])
        self.assertEqual(result['first_public_stop_close_point'],599999)

    def test_missing_conflicting_or_bad_brackets_not_chosen_away(self):
        r,o,b=fixture();del b[599999]
        self.assertEqual(measure(r,o,b)['state'],'UNKNOWN_PUBLIC_GRID')
        r,o,b=fixture();b[599999].append(dict(b[599999][0],close='100.5'))
        self.assertEqual(measure(r,o,b)['conflicts'],[599999])
        r,o,b=fixture();o['protection_history']=[]
        with self.assertRaisesRegex(ValueError,'brackets'):measure(r,o,b)

    def test_same_side_mirror_and_schema_missing_fatal(self):
        r,o,b=fixture();r['side']='short';o['original_stop_price']='101'
        o['protection_history'][0]['triggerPrice']='101';o['protection_history'][1]['triggerPrice']='98'
        b[599999][0].update(high='102',close='101.5')
        self.assertEqual(measure(r,o,b)['first_public_stop_close_point'],599999)
        del r['successor_candidate_id']
        with self.assertRaises(KeyError):measure(r,o,b)

    def test_certified_span_changed_or_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/'date=2026-10-12/segment=000001.jsonl';path.parent.mkdir()
            row=dict(symbol='X',kind='TEST',previous_record_sha256='old')
            raw=canonical(dict(row,record_sha256=digest(canonical(row))))+b'\n';path.write_bytes(raw)
            span=dict(path=path.relative_to(root).as_posix(),committed_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            proof=dict(terminal_head_verified=True,reused_full_chain_proof=True,verified_prefix_segments=[span],verified_tail_segments=[],captured_head={})
            selected=[];scan(root,proof,{'X'},selected.append);self.assertEqual(len(selected),1)
            bad=deepcopy(proof);bad['verified_prefix_segments'][0]['sha256']='bad'
            with self.assertRaisesRegex(ValueError,'changed'):scan(root,bad,{'X'},lambda row:None)
            bad=deepcopy(proof);bad['verified_tail_segments']=[dict(path=span['path'],start=0,end=len(raw),sha256=span['sha256'])]
            with self.assertRaisesRegex(ValueError,'overlap'):scan(root,bad,{'X'},lambda row:None)


if __name__=='__main__':unittest.main()
