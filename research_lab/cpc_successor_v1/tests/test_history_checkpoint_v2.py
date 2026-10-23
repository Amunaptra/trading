import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.entry_admission_v2 import AdmissionBounds, ClosedBarAdmission
from research_lab.cpc_successor_v1.history_checkpoint_v2 import (
    envelope, read_checkpoint, write_checkpoint, MAX_BYTES)

FIVE = 300000
NOW = 100 * FIVE + 200
CONTRACT = dict(membership_sha256='a'*64, entry_policy_sha256='b'*64,
                feed_policy_sha256='c'*64, retained_bars=24)


def history(symbol='AAAUSDT'):
    return [dict(schema_version='CPCSuccessorClosed5mReceiptV2', symbol=symbol,
        timeframe='5m', market_environment='binance_usdm_public', closed=True,
        runtime_authority='NONE', execution_authority='NONE',
        open_time=i*FIVE, close_time=(i+1)*FIVE-1,
        open='100', high='102', low='99', close='101',
        received_at_ms=NOW-100, event_time_ms=NOW-100,
        source_ref=f'original-rest:{symbol}:{i}',
        receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT')
        for i in range(76,100)]


def core(symbols=('AAAUSDT',)):
    return ClosedBarAdmission(symbols, AdmissionBounds())


class HistoryCheckpointTests(unittest.TestCase):
    def test_atomic_roundtrip_preserves_original_receipts_without_tasks(self):
        rows = history()
        rows[-1]['receipt_origin'] = 'LIVE_WS_CLOSED_EVENT'
        rows[-1]['source_ref'] = 'original-live-close'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'history.json'
            write_checkpoint(path, envelope({'AAAUSDT':rows}, saved_at_ms=NOW, **CONTRACT))
            checkpoint = read_checkpoint(path, as_of_ms=NOW+1000, **CONTRACT)
        restored = core()
        report = restored.restore_history(checkpoint['histories'], as_of_ms=NOW+1000)
        self.assertEqual(report['restored_symbols'], ['AAAUSDT'])
        self.assertEqual(restored.export_history(), {'AAAUSDT':rows})
        self.assertEqual(restored.take_batch(as_of_ms=NOW+1000), [])
        self.assertEqual(report['cached_closes_scheduled'], 0)

    def test_replayed_close_suppressed_and_next_actual_close_can_schedule(self):
        restored = core()
        rows = history()
        restored.restore_history({'AAAUSDT':rows}, as_of_ms=NOW)
        replay = dict(rows[-1], receipt_origin='LIVE_WS_CLOSED_EVENT')
        self.assertEqual(restored.ingest(replay, as_of_ms=NOW)['status'], 'DUPLICATE')
        next_row = dict(replay, open_time=100*FIVE, close_time=101*FIVE-1,
                        event_time_ms=NOW+FIVE-100, received_at_ms=NOW+FIVE-100)
        self.assertEqual(restored.ingest(next_row, as_of_ms=NOW+FIVE)['status'], 'CLOSED_BAR_QUEUED')
        work = restored.take_batch(as_of_ms=NOW+FIVE)
        self.assertEqual(len(work), 1)
        self.assertEqual(work[0]['status'], 'CLOSED_BAR_WORK_READY')
        self.assertEqual(work[0]['source']['latest_received_at_ms'], next_row['received_at_ms'])

    def test_stale_history_does_not_get_refreshed_by_restart(self):
        restored = core()
        report = restored.restore_history({'AAAUSDT':history()}, as_of_ms=NOW+FIVE)
        self.assertEqual(report['restored_symbols'], [])
        self.assertIn('latest_closed_5m_not_received', report['rejected_symbols']['AAAUSDT'])
        self.assertEqual(restored.snapshot()['cached_bars'], 0)

    def test_invalid_symbol_isolated_and_healthy_symbol_retained(self):
        histories = {'AAAUSDT':history(), 'BBBUSDT':history('BBBUSDT')}
        histories['BBBUSDT'][3]['close_time'] += FIVE
        restored = core(tuple(histories))
        report = restored.restore_history(histories, as_of_ms=NOW)
        self.assertEqual(report['restored_symbols'], ['AAAUSDT'])
        self.assertIn('BBBUSDT', report['rejected_symbols'])
        self.assertEqual(restored.snapshot()['cached_bars'], 24)

    def test_restore_never_overwrites_live_owner(self):
        restored = core()
        restored.seed('AAAUSDT', history(), as_of_ms=NOW)
        with self.assertRaisesRegex(ValueError, 'empty_owner'):
            restored.restore_history({'AAAUSDT':history()}, as_of_ms=NOW)

    def test_receipt_validation_matrix(self):
        for mutation in ('future', 'gap', 'duplicate', 'demo', 'authority', 'nan', 'forming',
                         'origin', 'oversize', 'short', 'wrong_symbol', 'zero_receipt'):
            with self.subTest(mutation=mutation):
                rows = history()
                if mutation=='future': rows[-1]['received_at_ms']=NOW+1
                elif mutation=='gap': rows[8]['open_time']-=FIVE; rows[8]['close_time']-=FIVE
                elif mutation=='duplicate': rows[8]=copy.deepcopy(rows[7])
                elif mutation=='demo': rows[-1]['market_environment']='binance_futures_demo'
                elif mutation=='authority': rows[-1]['execution_authority']='V4'
                elif mutation=='nan': rows[-1]['close']='nan'
                elif mutation=='forming': rows[-1]['closed']=False
                elif mutation=='origin': rows[-1]['receipt_origin']='CACHE_RESTAMPED'
                elif mutation=='oversize': rows[-1]['source_ref']='x'*257
                elif mutation=='short': rows.pop(0)
                elif mutation=='wrong_symbol': rows[-1]['symbol']='BBBUSDT'
                else: rows[-1]['received_at_ms']=0
                restored=core()
                report=restored.restore_history({'AAAUSDT':rows}, as_of_ms=NOW)
                self.assertEqual(report['restored_symbols'], [])
                self.assertEqual(restored.snapshot()['pending_symbols'], 0)

    def test_unknown_universe_rejects_whole_envelope_without_mutation(self):
        restored=core()
        with self.assertRaisesRegex(ValueError, 'foreign_symbol'):
            restored.restore_history({'BBBUSDT':history('BBBUSDT')}, as_of_ms=NOW)
        self.assertEqual(restored.snapshot()['cached_bars'], 0)

    def test_export_is_deep_copy_and_excludes_conflicts_and_incomplete(self):
        restored=core(('AAAUSDT','BBBUSDT'))
        restored.seed('AAAUSDT', history(), as_of_ms=NOW)
        exported=restored.export_history()
        self.assertNotIn('BBBUSDT', exported)
        exported['AAAUSDT'][0]['close']='500'
        self.assertEqual(restored.export_history()['AAAUSDT'][0]['close'], '101')
        conflict=dict(history()[-1], receipt_origin='LIVE_WS_CLOSED_EVENT', close='100.5')
        restored.ingest(conflict, as_of_ms=NOW)
        self.assertEqual(restored.export_history(), {})

    def test_contract_change_checksum_future_save_and_truncation_rejected(self):
        original=envelope({'AAAUSDT':history()}, saved_at_ms=NOW, **CONTRACT)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.json'
            write_checkpoint(path, original)
            for key in ('membership_sha256','entry_policy_sha256','feed_policy_sha256','retained_bars'):
                changed=dict(CONTRACT, **{key:48 if key=='retained_bars' else 'd'*64})
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'contract_mismatch'):
                    read_checkpoint(path, as_of_ms=NOW, **changed)
            with self.assertRaisesRegex(ValueError, 'future_save'):
                read_checkpoint(path, as_of_ms=NOW-1, **CONTRACT)
            damaged=json.loads(original);damaged['histories']['AAAUSDT'][0]['close']='88'
            write_checkpoint(path,json.dumps(damaged).encode())
            with self.assertRaisesRegex(ValueError, 'checksum'):
                read_checkpoint(path, as_of_ms=NOW, **CONTRACT)
            write_checkpoint(path,original[:100])
            with self.assertRaises(ValueError):read_checkpoint(path, as_of_ms=NOW, **CONTRACT)

    def test_interrupted_replacement_retains_prior_cache_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.json'
            original=envelope({'AAAUSDT':history()}, saved_at_ms=NOW, **CONTRACT)
            write_checkpoint(path,original)
            with patch('research_lab.cpc_successor_v1.history_checkpoint_v2.os.replace', side_effect=OSError('test')):
                with self.assertRaises(OSError):write_checkpoint(path,b'new interrupted cache')
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(list(Path(folder).iterdir()),[path])

    def test_duplicate_json_keys_and_oversize_read_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.json'
            write_checkpoint(path,b'{"schema_version":1,"schema_version":2}')
            with self.assertRaisesRegex(ValueError,'duplicate_key'):
                read_checkpoint(path,as_of_ms=NOW,**CONTRACT)
            with patch('research_lab.cpc_successor_v1.history_checkpoint_v2.MAX_BYTES',32):
                path.write_bytes(b'x'*33)
                with self.assertRaisesRegex(ValueError,'byte_bound'):
                    read_checkpoint(path,as_of_ms=NOW,**CONTRACT)

    def test_receipt_after_save_rejected_even_if_before_restart(self):
        rows=history();rows[-1]['received_at_ms']=NOW+10
        raw=envelope({'AAAUSDT':rows},saved_at_ms=NOW,**CONTRACT)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.json';write_checkpoint(path,raw)
            with self.assertRaisesRegex(ValueError,'save_precedes_receipt'):
                read_checkpoint(path,as_of_ms=NOW+100,**CONTRACT)

    def test_full_1024_scope_fits_declared_bounds(self):
        symbols=tuple(f'T{i}USDT' for i in range(1024))
        histories={s:history(s) for s in symbols}
        raw=envelope(histories,saved_at_ms=NOW,**CONTRACT)
        self.assertLess(len(raw),MAX_BYTES)
        restored=ClosedBarAdmission(symbols,AdmissionBounds(max_symbols=1024))
        report=restored.restore_history(histories,as_of_ms=NOW)
        self.assertEqual(len(report['restored_symbols']),1024)
        self.assertEqual(restored.snapshot()['cached_bars'],1024*24)
        self.assertEqual(restored.take_batch(as_of_ms=NOW),[])


if __name__=='__main__':unittest.main()
