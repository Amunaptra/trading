import unittest
from decimal import Decimal
from copy import deepcopy
from dataclasses import replace
from research_lab.cpc_successor_v1 import correction_phase_v3 as m
from tools.analyze_successor_correction_phase import analyze_history, phase_plan, summarize


def bars(side='long'):
    rows=[]
    for n in range(8):
        c=98;hi=110 if n==2 else 100;lo=90 if n==5 else 96
        if side=='short':c,hi,lo=200-c,200-lo,200-hi
        rows.append(dict(close_time=(n+1)*300000-1,open_time=n*300000,
                         open=c,close=c,high=hi,low=lo,received_at_ms=(n+1)*300000,
                         receipt_origin='LIVE_WS_CLOSED_EVENT'))
    return rows


def after(n,close,low=None,high=None):
    return dict(close_time=(n+1)*300000-1,open_time=n*300000,open=close,close=close,
                high=close+1 if high is None else high,low=close-1 if low is None else low,
                received_at_ms=(n+1)*300000,receipt_origin='LIVE_WS_CLOSED_EVENT')


class CorrectionTests(unittest.TestCase):
    def state(self,side='long'):
        state=m.create('X')
        for row in bars(side):state=m.advance(state,row,as_of_ms=row['received_at_ms'])
        return state

    def test_confirmation_precedes_cross_and_mirrors(self):
        for side,close in [('long',111),('short',89)]:
            state=self.state(side);seed=getattr(state,side)
            self.assertEqual(seed.status,'PENDING');self.assertIsNone(seed.first_cross)
            crossed=m.advance(state,after(8,close),as_of_ms=2700000)
            self.assertEqual(getattr(crossed,side).status,'CROSSED')
            self.assertEqual(getattr(crossed,side).identity,seed.identity)

    def test_never_cross_is_retained_and_not_zero_r(self):
        rows=analyze_history('X',bars()+[after(8,98),after(9,97)])
        summary=summarize(rows);self.assertTrue(rows)
        long=[r for r in rows if r['seed']['side']=='long'][0]
        self.assertEqual(long['terminal_status'],'WINDOW_END_PENDING')
        self.assertEqual({p['phase'] for p in long['phases']},{'CONFIRMATION'})
        for g in summary['groups']:
            if g['side']=='long' and g['phase']=='CROSS':
                self.assertEqual(g['phase_available'],0);self.assertIsNone(g['ideal_mean_r'])

    def test_origin_close_failure_terminal_not_reanimated(self):
        state=self.state();identity=state.long.identity
        state=m.advance(state,after(8,89),as_of_ms=2700000)
        state=m.advance(state,after(9,111),as_of_ms=3000000)
        self.assertEqual(state.long.identity,identity)
        self.assertEqual(state.long.status,'ORIGIN_CLOSE_FAILED')

    def test_wick_preinvalid_only_common_stop(self):
        rows=analyze_history('X',bars()+[after(8,111,89,112)])
        long=[r for r in rows if r['seed']['side']=='long'][0]
        plans={p['geometry']:p for p in long['phases'] if p['phase']=='CROSS'}
        self.assertEqual(plans['COMMON_ORIGIN']['state'],'GEOMETRY_INVALIDATED_BEFORE_SIGNAL')
        self.assertNotEqual(plans['PHASE_THREE_BAR']['state'],'GEOMETRY_INVALIDATED_BEFORE_SIGNAL')

    def test_confirmation_plan_not_pivot_extreme(self):
        state=self.state();seed=state.events[-1]['owner'];plan=phase_plan(seed,bars(),7,'CONFIRMATION','COMMON_ORIGIN')
        self.assertEqual(Decimal(plan['reference']),Decimal('98'))
        self.assertEqual(Decimal(plan['stop']),Decimal('90'))

    def test_duplicate_gap_conflict_future(self):
        state=self.state();self.assertIs(m.advance(state,bars()[-1],as_of_ms=2400000),state)
        for row,asof in [(after(9,98),3000000),(after(8,98),2400000),(after(7,99),2400000)]:
            with self.assertRaises(ValueError):m.advance(state,row,as_of_ms=asof)

    def test_future_path_does_not_change_seed_or_confirm_plan(self):
        a=analyze_history('X',bars()+[after(8,111)])
        b=analyze_history('X',bars()+[after(8,89)])
        aa=[r for r in a if r['seed']['side']=='long'][0];bb=[r for r in b if r['seed']['side']=='long'][0]
        self.assertEqual(aa['seed'],bb['seed'])
        for key in ('reference','stop','target','signal_close'):
            self.assertEqual(aa['phases'][0][key],bb['phases'][0][key])

    def test_metadata_independent_and_root_unchanged(self):
        state=m.create('X');root=m.root.create('X')
        for row in bars():
            changed=dict(row,stop=1,target=999,outcome='tp',regime='new')
            state=m.advance(state,changed,as_of_ms=row['received_at_ms'])
            root=m.root.advance(root,row,as_of_ms=row['received_at_ms'])
            self.assertEqual(state.prices,root)

    def test_already_beyond_not_fabricated_later_cross(self):
        seq=bars();seq[-1].update(open=111,close=111,high=112)
        state=m.create('X')
        for row in seq:state=m.advance(state,row,as_of_ms=row['received_at_ms'])
        self.assertEqual(state.long.status,'ALREADY_BEYOND_ON_CONFIRMATION')
        self.assertIsNone(state.long.first_cross)

    def test_new_pair_replacement_priority(self):
        state=self.state();old=state.long.identity;clock=2699999
        new_origin=m.root.Turn('LOW',95,2099999,clock)
        new_boundary=m.root.Turn('HIGH',105,1799999,2399999)
        state=replace(state,prices=replace(state.prices,turns=(new_boundary,new_origin)))
        state=m.advance(state,after(8,111),as_of_ms=2700000)
        terminal=[e for e in state.events if e['kind']=='SEED_TERMINAL']
        self.assertEqual(terminal[0]['owner']['identity'],old)
        self.assertEqual(terminal[0]['owner']['status'],'REPLACED')
        self.assertNotEqual(state.long.identity,old)
        self.assertFalse(any(e['kind']=='SEED_CROSSED' for e in state.events))


if __name__=='__main__':unittest.main()
