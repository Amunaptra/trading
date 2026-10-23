"""New active closes publish before cold legacy API/history work, no IO."""
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from execution_layer_v4 import sync_closed_trades_once as module


class ClosePublishPriorityTests(unittest.TestCase):
    def test_publication_stamp_does_not_rewrite_existing_history(self):
        old=dict(id='old',updated_at='old-time')
        new=dict(id='new',updated_at='projection-time')
        with patch.object(module,'utc_now',return_value='publish-time'):
            rows=module.stamp_new_close_publication([old,new],[old,new],[dict(old)])
        self.assertEqual(rows[0],dict(id='old',updated_at='old-time'))
        self.assertEqual(rows[1]['updated_at'],'publish-time')
        self.assertEqual(rows[1]['projection_completed_at'],'projection-time')
        self.assertEqual(rows[1]['publication_timing_version'],2)

    def run_case(self,priority=True,known=(),successor_only=False,successor_open=False):
        intents=[]
        for symbol,engine,identity in [('AAAUSDT','cpc_successor_entry_v2','a'),
                ('BBBUSDT','cpc_successor_entry_v2','b'),('OLDUSDT','legacy','c'),
                ('OLD2USDT','legacy','d')]:
            intents.append(dict(symbol=symbol,side='long',engine=engine,plan_hash=identity*64,
                created_at='2026-10-06T10:00:00+00:00',source_plan=dict(symbol=symbol,
                    side='long',entry='100',original_entry='100',stop='95',tp1='105',engine=engine)))
        client=Mock()
        def trades(symbol,limit):
            if successor_open and symbol in ('AAAUSDT','BBBUSDT'):
                return dict(ok=True,data=[dict(side='BUY',price='100',qty='1',commission='.04',
                    realizedPnl='0',time=1791280800000,orderId=1)])
            return dict(ok=True,data=[dict(side='BUY',price='100',qty='1',commission='.04',
                realizedPnl='0',time=1791280800000,orderId=1),
                dict(side='SELL',price='105',qty='1',commission='.04',realizedPnl='5',
                time=1791280900000,orderId=2)])
        client.user_trades.side_effect=trades
        client.all_algo_orders.return_value=dict(ok=True,data=[])
        client.signed_get.return_value=dict(ok=True,data=dict(clientOrderId='v4tp1_fixture',type='MARKET'))
        with patch.object(module,'read_jsonl_tail',return_value=intents),\
                patch.object(module,'load_cpc_runtime_intents',return_value=[]),\
                patch.object(module,'next_intent_bounds',return_value={}),\
                patch.object(module,'actual_submit_bounds',return_value={}),\
                patch.object(module,'BinanceClient',return_value=client),\
                patch.object(module,'load_shadow_research_index',return_value=({},{})) as shadow:
            rows=module.build_closed_rows(dict(runtime_dir=str(Path('/unused'))),
                known_closed_plan_hashes=set(known),prioritize_new_successor_closes=priority,
                successor_only=successor_only)
            return rows,[r.args[0] for r in client.user_trades.call_args_list],shadow.call_count

    def test_all_fresh_successor_closes_finish_before_legacy_reads(self):
        rows,symbols,shadow_calls=self.run_case()
        self.assertEqual({r['symbol'] for r in rows},{'AAAUSDT','BBBUSDT'})
        self.assertEqual(set(symbols),{'AAAUSDT','BBBUSDT'});self.assertEqual(shadow_calls,0)

    def test_legacy_catchup_runs_after_successor_rows_are_known(self):
        rows,symbols,shadow_calls=self.run_case(known=('a'*64,'b'*64))
        self.assertEqual({r['symbol'] for r in rows},{'OLDUSDT','OLD2USDT'})
        self.assertEqual(set(symbols),{'OLDUSDT','OLD2USDT'});self.assertEqual(shadow_calls,1)

    def test_default_projector_remains_backward_compatible(self):
        rows,symbols,shadow_calls=self.run_case(priority=False)
        self.assertEqual(len(rows),4);self.assertEqual(len(symbols),4)
        self.assertEqual(shadow_calls,1)

    def test_open_successor_does_not_trigger_legacy_polling_in_hot_cycle(self):
        rows,symbols,shadow_calls=self.run_case(successor_only=True,successor_open=True)
        self.assertEqual(rows,[])
        self.assertEqual(set(symbols),{'AAAUSDT','BBBUSDT'})
        self.assertEqual(shadow_calls,0)

    def test_hot_cycle_keeps_all_successor_closes_and_known_tombstones(self):
        rows,symbols,_=self.run_case(successor_only=True,known=('a'*64,))
        self.assertEqual([r['symbol'] for r in rows],['BBBUSDT'])
        self.assertEqual(symbols,['BBBUSDT'])

    def test_full_catchup_still_finds_legacy_when_successor_open(self):
        rows,symbols,_=self.run_case(successor_open=True)
        self.assertEqual({r['symbol'] for r in rows},{'OLDUSDT','OLD2USDT'})
        self.assertEqual(len(symbols),4)


if __name__=='__main__':unittest.main()
