import copy
import unittest

from research_lab.cpc_successor_v1.entry_admission_v2 import (
    AdmissionBounds, ClosedBarAdmission, evaluate_closed_work)
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs


def prepared(side='long', symbols=('AAAUSDT',), batch_size=12):
    args = inputs(side)
    core = ClosedBarAdmission(symbols, AdmissionBounds(batch_size=batch_size, max_close_delay_ms=1000))
    base = copy.deepcopy(args['receipts'][:-1])
    now = base[-1]['close_time'] + 200
    for row in base:
        row.update(receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
                   received_at_ms=now, event_time_ms=now)
    core.seed('AAAUSDT', base, as_of_ms=now)
    live = dict(args['receipts'][-1], receipt_origin='LIVE_WS_CLOSED_EVENT')
    return core, args, live


class AdmissionTests(unittest.TestCase):
    def test_bootstrap_is_history_only_and_has_no_tasks(self):
        core, args, row = prepared()
        self.assertEqual(core.take_batch(as_of_ms=args['as_of_ms']), [])
        self.assertFalse(core.snapshot()['transport_installed'])
        self.assertEqual(core.snapshot()['exchange_writes'], 0)

    def test_both_sides_use_closed_pattern_not_opposite_hourly_regime_gate(self):
        for side in ('long', 'short'):
            core, args, row = prepared(side)
            core.ingest(row, as_of_ms=args['as_of_ms'])
            work = core.take_batch(as_of_ms=args['as_of_ms'])[0]
            other = inputs('short' if side == 'long' else 'long')
            results = evaluate_closed_work(work, structures={side: args['structure'],
                other['structure']['side']: other['structure']},
                barriers={side: args['barriers'], other['structure']['side']: other['barriers']},
                policy=args['policy'], as_of_ms=args['as_of_ms'], max_close_delay_ms=1000)
            self.assertEqual(results[side]['status'], 'ENTRY_WINDOW_OBSERVED', results)
            self.assertEqual(results[side]['regime_context']['confidence'], .2)
            self.assertFalse(results[side]['market_read_requested'])
            self.assertFalse(results[side]['eligible_for_execution'])

    def test_repeated_close_retains_first_receipt_and_only_one_task(self):
        core, args, row = prepared()
        core.ingest(row, as_of_ms=args['as_of_ms'])
        duplicate = dict(row, received_at_ms=args['as_of_ms'])
        self.assertEqual(core.ingest(duplicate, as_of_ms=args['as_of_ms'])['status'], 'DUPLICATE')
        work = core.take_batch(as_of_ms=args['as_of_ms'])[0]
        self.assertEqual(work['source']['latest_received_at_ms'], row['received_at_ms'])
        self.assertEqual(core.ingest(duplicate, as_of_ms=args['as_of_ms'])['status'], 'DUPLICATE')
        self.assertEqual(core.take_batch(as_of_ms=args['as_of_ms']), [])

    def test_queue_ttl_and_consumer_revalidation_prevent_serial_stale_chase(self):
        core, args, row = prepared()
        core.ingest(row, as_of_ms=args['as_of_ms'])
        work = core.take_batch(as_of_ms=args['as_of_ms'])[0]
        with self.assertRaisesRegex(ValueError, 'close_age_exceeded'):
            evaluate_closed_work(work, structures={}, barriers={}, policy=args['policy'],
                as_of_ms=args['as_of_ms']+1000, max_close_delay_ms=1000)
        core, args, row = prepared()
        core.ingest(row, as_of_ms=args['as_of_ms'])
        work = core.take_batch(as_of_ms=args['as_of_ms']+1000)[0]
        self.assertEqual(work['status'], 'UNAVAILABLE')
        self.assertIn('current_entry_close_age_exceeded', work['reason_codes'])
        self.assertNotIn('receipts', work)

    def test_gap_not_silently_filled_and_live_duplicates_cannot_repair_it(self):
        core, args, row = prepared()
        row.update(open_time=row['open_time']+300000, close_time=row['close_time']+300000,
                   event_time_ms=row['event_time_ms']+300000, received_at_ms=row['received_at_ms']+300000)
        at=row['received_at_ms']+100
        core.ingest(row, as_of_ms=at)
        work=core.take_batch(as_of_ms=at)[0]
        self.assertEqual(work['reason_codes'], ['five_minute_receipt_gap'])

    def test_conflict_blocks_subsequent_closes_until_explicit_repair(self):
        core, args, row = prepared()
        core.ingest(row, as_of_ms=args['as_of_ms'])
        result=core.ingest(dict(row, close=101.5), as_of_ms=args['as_of_ms'])
        self.assertEqual(result['status'], 'UNAVAILABLE')
        self.assertEqual(core.snapshot()['pending_symbols'], 0)
        next_row=dict(row, open_time=row['open_time']+300000, close_time=row['close_time']+300000,
            event_time_ms=row['event_time_ms']+300000, received_at_ms=row['received_at_ms']+300000)
        result=core.ingest(next_row, as_of_ms=next_row['received_at_ms']+100)
        self.assertEqual(result['reason_codes'], ['history_conflict_requires_explicit_repair'])

    def test_unknown_symbol_future_clock_demo_and_unbounded_payload_fail(self):
        for change in ('symbol', 'future', 'demo', 'payload', 'forming', 'origin'):
            core, args, row = prepared()
            if change=='symbol':row['symbol']='BBBUSDT'
            elif change=='future':row['received_at_ms']=args['as_of_ms']+1
            elif change=='demo':row['market_environment']='binance_futures_demo'
            elif change=='payload':row['source_ref']='x'*257
            elif change=='forming':row['closed']=False
            else:row['receipt_origin']='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'
            with self.assertRaises(ValueError):core.ingest(row, as_of_ms=args['as_of_ms'])
            self.assertEqual(core.snapshot()['pending_symbols'], 0)

    def test_context_delay_is_visible_and_wrong_or_future_context_not_substituted(self):
        core,args,row=prepared();core.ingest(row,as_of_ms=args['as_of_ms'])
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        def evaluate(structures):
            return evaluate_closed_work(work,structures=structures,barriers={},policy=args['policy'],
                as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)['long']
        self.assertEqual(evaluate({})['status'],'WAIT_CONTEXT')
        self.assertEqual(evaluate({'long':dict(args['structure'],decision_time=0)})['status'],'UNAVAILABLE')
        self.assertEqual(evaluate({'long':dict(args['structure'],source_bridge={'as_of_ms':args['as_of_ms']+1})})['status'],'UNAVAILABLE')

    def test_resource_bounds_and_batch_size_do_not_impose_one_signal_or_coin(self):
        symbols=tuple(f'T{i}USDT' for i in range(600))
        core=ClosedBarAdmission(symbols,AdmissionBounds())
        row=prepared()[2];at=row['received_at_ms']+100
        for symbol in symbols:core.ingest(dict(row,symbol=symbol),as_of_ms=at)
        self.assertEqual(core.snapshot()['pending_symbols'],600)
        first=core.take_batch(as_of_ms=at)
        self.assertEqual(len(first),12)
        self.assertEqual(core.snapshot()['pending_symbols'],588)
        while core.snapshot()['pending_symbols']:core.take_batch(as_of_ms=at)
        self.assertEqual(core.snapshot()['counters']['closed_bar_work_ready'],600)
        with self.assertRaises(ValueError):ClosedBarAdmission((*symbols,'EXTRAUSDT'),AdmissionBounds())
        with self.assertRaises(ValueError):AdmissionBounds(batch_size=13)
        with self.assertRaises(ValueError):AdmissionBounds(retained_bars=23)

    def test_coalescing_cache_bound_and_hour_rollover_do_not_relabel_old_context(self):
        core,args,row=prepared()
        for i in range(30):
            close=dict(row,open_time=row['open_time']+i*300000,close_time=row['close_time']+i*300000,
                event_time_ms=row['event_time_ms']+i*300000,received_at_ms=row['received_at_ms']+i*300000)
            core.ingest(close,as_of_ms=close['received_at_ms']+100)
        self.assertEqual(core.snapshot()['cached_bars'],24)
        self.assertEqual(core.snapshot()['pending_symbols'],1)
        self.assertEqual(core.snapshot()['counters']['superseded_unprocessed_closes'],29)
        work=core.take_batch(as_of_ms=close['received_at_ms']+100)[0]
        self.assertEqual(work['close_time'],close['close_time'])
        self.assertGreater(work['decision_time'],args['structure']['decision_time'])

    def test_inputs_and_snapshot_are_not_mutable_handles_to_cache(self):
        core,args,row=prepared();before=copy.deepcopy(row)
        core.ingest(row,as_of_ms=args['as_of_ms'])
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        work['receipts'][-1]['close']=9000
        self.assertEqual(row,before)
        self.assertEqual(core.ingest(row,as_of_ms=args['as_of_ms'])['status'],'DUPLICATE')

    def test_late_close_is_history_not_a_retimed_entry(self):
        core,args,row=prepared()
        result=core.ingest(row,as_of_ms=row['close_time']+1001)
        self.assertEqual(result['status'],'EXPIRED')
        self.assertEqual(core.take_batch(as_of_ms=row['close_time']+1001),[])
        self.assertEqual(core.snapshot()['cached_bars'],13)

    def test_explicit_conflict_repair_does_not_generate_fresh_work(self):
        core,args,row=prepared()
        core.ingest(row,as_of_ms=args['as_of_ms'])
        core.ingest(dict(row,close=101.5),as_of_ms=args['as_of_ms'])
        history=copy.deepcopy(list(core._bars['AAAUSDT'].values()))
        for r in history:r.update(receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
            received_at_ms=args['as_of_ms'],event_time_ms=args['as_of_ms'])
        core.seed('AAAUSDT',history,as_of_ms=args['as_of_ms'])
        self.assertEqual(core.snapshot()['conflicted_symbols'],0)
        self.assertEqual(core.take_batch(as_of_ms=args['as_of_ms']),[])
        self.assertEqual(core.snapshot()['counters']['conflicting_history'],1)

    def test_final_hour_close_keeps_old_context_and_next_close_uses_new_context(self):
        core,args,row=prepared()
        for i in range(12):
            r=dict(row,open_time=row['open_time']+i*300000,close_time=row['close_time']+i*300000,
                received_at_ms=row['received_at_ms']+i*300000,event_time_ms=row['event_time_ms']+i*300000)
            core.ingest(r,as_of_ms=r['received_at_ms']+100)
        work=core.take_batch(as_of_ms=r['received_at_ms']+100)[0]
        self.assertEqual(work['decision_time'],args['structure']['decision_time'])
        i=12
        r=dict(row,open_time=row['open_time']+i*300000,close_time=row['close_time']+i*300000,
            received_at_ms=row['received_at_ms']+i*300000,event_time_ms=row['event_time_ms']+i*300000)
        core.ingest(r,as_of_ms=r['received_at_ms']+100)
        self.assertEqual(core.take_batch(as_of_ms=r['received_at_ms']+100)[0]['decision_time'],
                         args['structure']['decision_time']+3600000)

    def test_late_history_eviction_cannot_crash_old_queued_task(self):
        core,args,row=prepared()
        core.ingest(row,as_of_ms=args['as_of_ms'])
        for i in range(1,26):
            r=dict(row,open_time=row['open_time']+i*300000,close_time=row['close_time']+i*300000,
                event_time_ms=row['event_time_ms']+i*300000,received_at_ms=row['received_at_ms']+i*300000)
            core.ingest(r,as_of_ms=r['close_time']+1001)
        work=core.take_batch(as_of_ms=r['close_time']+1001)[0]
        self.assertEqual(work['status'],'UNAVAILABLE')
        self.assertEqual(work['reason_codes'],['queued_close_no_longer_cached'])
