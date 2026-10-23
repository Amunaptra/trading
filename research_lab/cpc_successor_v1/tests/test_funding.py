import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

from research_lab.cpc_successor_v1.funding import (freeze_basis, label_funding, settlements,
    _raw_record, _canonical, ENDPOINT, attach_pending)
from research_lab.cpc_successor_v1.capture_store import CaptureStore
from research_lab.cpc_successor_v1.forward_ledger import ForwardLedger
from research_lab.cpc_successor_v1.mark_archive import archive_batch, read_archive


def fixture(side='long', end=1_060_000, funding=1_030_000):
    snapshot = dict(schema_version='CPCSuccessorSetupSnapshotV1', snapshot_id='s', symbol='BTCUSDT',
        side=side, decision_time=999_999, evidence_frozen_at_ms=1_000_000,
        movement={'risk_distance': 2}, runtime_authority='NONE', execution_authority='NONE')
    outcome = dict(schema_version='CPCSuccessorOutcomeV1', snapshot_id='s', status='CLOSED',
        closed_at_ms=end, estimated_net_r_ex_funding=1.9, runtime_authority='NONE', execution_authority='NONE')
    events = [dict(event_time_ms=t, next_funding_ms=funding if t<=funding else 2_000_000)
              for t in range(980_001, end+1, 1000)]
    events.append(dict(event_time_ms=end,next_funding_ms=funding if end<=funding else 2_000_000))
    actual = [dict(timestamp=900_000, rate=.001, mark_price=100, source_ref='previous'),
              dict(timestamp=funding+1, rate=.001, mark_price=110, source_ref='settled')]
    return snapshot, outcome, events, actual


class FundingTests(unittest.TestCase):
    def test_long_pays_and_short_receives_positive_settlement(self):
        for side, cost in [('long', .055), ('short', -.055)]:
            s,o,e,a=fixture(side)
            value=label_funding(s,o,freeze_basis(s,o,e),a)
            self.assertEqual(value['status'], 'COMPLETE')
            self.assertAlmostEqual(value['funding_cost_r'],cost)
            self.assertAlmostEqual(value['estimated_net_r_including_funding'],1.9-cost)
            self.assertEqual(o['estimated_net_r_ex_funding'],1.9)

    def test_negative_funding_is_credit_for_long(self):
        s,o,e,a=fixture(); a[1]['rate']=-.001
        self.assertLess(label_funding(s,o,freeze_basis(s,o,e),a)['funding_cost_r'],0)

    def test_zero_requires_contiguous_schedule_and_prior_boundary_receipt(self):
        s,o,e,a=fixture(end=1_020_000, funding=2_000_000)
        value=label_funding(s,o,freeze_basis(s,o,e),a[:1])
        self.assertEqual(value['funding_cost_r'],0)
        self.assertTrue(value['zero_cost_proven_by_schedule'])
        self.assertEqual(label_funding(s,o,freeze_basis(s,o,e),[])['status'],'UNAVAILABLE')

    def test_missing_rate_never_zero(self):
        s,o,e,a=fixture()
        self.assertEqual(label_funding(s,o,freeze_basis(s,o,e),a[:1])['status'],'UNAVAILABLE')

    def test_missing_schedule_gap_and_boundary_fail_closed(self):
        s,o,e,a=fixture()
        for broken in ([dict(r,next_funding_ms=None) for r in e],e[8:],e[:5]+e[12:]):
            self.assertEqual(freeze_basis(s,o,broken)['status'],'UNAVAILABLE')
        self.assertEqual(freeze_basis(s,o,[r for r in e if r['event_time_ms']>1_000_000])['reason_codes'],
                         ['funding_pre_entry_schedule_coverage_missing'])
        s,o,e,a=fixture(end=1_040_000)
        self.assertEqual(freeze_basis(s,o,e)['reason_codes'],['funding_boundary_ambiguous'])

    def test_conflicting_or_unexpected_settlement_fails_closed(self):
        s,o,e,a=fixture(); basis=freeze_basis(s,o,e)
        self.assertEqual(label_funding(s,o,basis,a+[a[1]])['status'],'UNAVAILABLE')
        self.assertEqual(label_funding(s,o,basis,a+[dict(a[1],timestamp=1_020_000)])['status'],'UNAVAILABLE')

    def test_atomic_basis_immutable_labels_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            s,o,e,a=fixture(); ledger=ForwardLedger(Path(directory)/'ledger.sqlite')
            ledger.append_snapshot(s,inserted_at_ms=1)
            basis=freeze_basis(s,o,e)
            ledger.append_outcome(o,inserted_at_ms=2,funding_basis=basis)
            value=label_funding(s,o,basis,a)
            self.assertEqual(ledger.append_funding(value),'INSERTED')
            ledger=ForwardLedger(ledger.path)
            self.assertEqual(ledger.append_funding(value),'ALREADY_PRESENT')
            with self.assertRaisesRegex(ValueError,'immutability'):
                ledger.append_funding(dict(value,funding_cost_r=0))
            with self.assertRaisesRegex(ValueError,'not_complete'):
                ledger.append_funding(dict(value,status='UNAVAILABLE'))

    def test_capture_and_archive_preserve_schedule_and_legacy_column_migrates(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); path=root/'marks.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE marks(symbol TEXT,event_ms INTEGER,received_ms INTEGER,price REAL,sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,UNIQUE(symbol,event_ms))')
            store=CaptureStore(path)
            store.append_mark(dict(e='markPriceUpdate',s='BTCUSDT',E=1000,p='100',T=2000),received_ms=1001,allowed_symbols={'BTCUSDT'})
            self.assertEqual(store.events('BTCUSDT',0,1100,limit=2)[0]['next_funding_ms'],2000)
            result=archive_batch(store,ForwardLedger(root/'ledger.sqlite'),root/'archive',now_ms=200_000_000,retention_ms=172_800_000)
            self.assertEqual(read_archive(Path(result['archive_file']))[0][-1],2000)

    def test_raw_exact_receipt_hash_price_and_readonly_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); cache=root/'data_lake/cache'; cache.mkdir(parents=True)
            raw=dict(symbol='BTCUSDT',fundingTime=1_030_001,fundingRate='.001',markPrice='110',rateType='Regular')
            ref=hashlib.sha256(_canonical(dict(source=ENDPOINT,symbol='BTCUSDT',payload=raw))).hexdigest()
            row=dict(symbol='BTCUSDT',timestamp=raw['fundingTime'],funding_rate=.001,source_ref=ref,received_at_ms=1_100_000,raw_payload=raw)
            envelope=dict(record=row,previous_hash=None,sequence=1)
            envelope['record_hash']=hashlib.sha256(_canonical(envelope)).hexdigest()
            path=root/'data_lake/market_state/binance_usdm/funding_settlements/date=1970-01-01/symbol=BTCUSDT/observations.jsonl'
            path.parent.mkdir(parents=True); path.write_bytes(_canonical(envelope)+b'\n')
            cached={k:v for k,v in row.items() if k!='raw_payload'}
            with closing(sqlite3.connect(cache/'shared_public_market.sqlite')) as db, db:
                db.execute('CREATE TABLE observations(kind,symbol,event,ref,payload)')
                db.execute('INSERT INTO observations VALUES(?,?,?,?,?)',('funding','BTCUSDT',raw['fundingTime'],ref,json.dumps(cached)))
            self.assertEqual(settlements(root,'BTCUSDT',1_000_000,1_060_000,as_of_ms=1_200_000)[0]['mark_price'],110)
            self.assertEqual(settlements(root,'BTCUSDT',1_000_000,1_060_000,as_of_ms=1_050_000),[])
            # End-to-end attachment from actual-shaped durable source receipts,
            # isolated from the real cohort and never touching an exchange.
            previous_raw=dict(raw,fundingTime=900_000)
            previous_ref=hashlib.sha256(_canonical(dict(source=ENDPOINT,symbol='BTCUSDT',payload=previous_raw))).hexdigest()
            previous=dict(row,timestamp=900_000,source_ref=previous_ref,raw_payload=previous_raw)
            signed=dict(record=previous,previous_hash=None,sequence=2)
            signed['record_hash']=hashlib.sha256(_canonical(signed)).hexdigest()
            path.write_bytes(_canonical(envelope)+b'\n'+_canonical(signed)+b'\n')
            with closing(sqlite3.connect(cache/'shared_public_market.sqlite')) as db, db:
                db.execute('INSERT INTO observations VALUES(?,?,?,?,?)',('funding','BTCUSDT',900_000,previous_ref,
                    json.dumps({k:v for k,v in previous.items() if k!='raw_payload'})))
            runtime=root/'research_lab/runtime'; runtime.mkdir(parents=True)
            ledger=ForwardLedger(runtime/'ledger.sqlite'); s,o,e,_=fixture()
            ledger.append_snapshot(s,inserted_at_ms=1)
            ledger.append_outcome(o,inserted_at_ms=2,funding_basis=freeze_basis(s,o,e))
            report=attach_pending(root,ledger,as_of_ms=1_200_000)
            self.assertEqual(report['complete_inserted'],1)
            self.assertEqual(attach_pending(root,ForwardLedger(ledger.path),as_of_ms=1_200_001)['complete_inserted'],0)
            with closing(ledger._connect()) as db:
                adjusted=json.loads(db.execute('SELECT payload_json FROM funding_labels').fetchone()[0])
                original=json.loads(db.execute('SELECT payload_json FROM outcomes').fetchone()[0])
            self.assertAlmostEqual(adjusted['estimated_net_r_including_funding'],1.845)
            self.assertEqual(original,o)
            envelope['record_hash']='bad'; path.write_bytes(_canonical(envelope)+b'\n')
            with self.assertRaisesRegex(ValueError,'hash_invalid'):
                _raw_record(root,cached)

    def test_idle_worker_report_has_no_exchange_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); runtime=root/'research_lab/runtime'; runtime.mkdir(parents=True)
            report=attach_pending(root,ForwardLedger(runtime/'ledger.sqlite'),as_of_ms=1)
            self.assertEqual(report['health_state'],'IDLE_NO_CLOSED_OUTCOMES')
            self.assertEqual(report['exchange_requests'],0)


if __name__ == '__main__':
    unittest.main()
