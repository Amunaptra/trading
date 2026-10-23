import importlib.util
from pathlib import Path
import sys
import unittest
from dataclasses import replace

SOURCE=Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry/setup_lifecycle_v3.py'
spec=importlib.util.spec_from_file_location('setup_geometry_stage',SOURCE)
stage=importlib.util.module_from_spec(spec);sys.modules[spec.name]=stage;spec.loader.exec_module(stage)
BASELINE=Path(__file__).resolve().parents[1]/'research_lab/cpc_successor_v1/setup_lifecycle_v3.py'
old_spec=importlib.util.spec_from_file_location('setup_geometry_baseline',BASELINE)
legacy=importlib.util.module_from_spec(old_spec);sys.modules[old_spec.name]=legacy;old_spec.loader.exec_module(legacy)

def series(side='long'):
    raw=[(9,10,8,9),(9,12,9,11),(11,11.2,9.5,10.8),(10.8,11,10.3,10.7),
         (10.7,11.1,10.4,10.9),(10.9,11.2,10.5,11),(11,12.5,10.6,12.2)]
    result=[]
    for i,(o,h,l,c) in enumerate(raw):
        if side=='short':o,h,l,c=20-o,20-l,20-h,20-c
        result.append(dict(close_time=(i+1)*stage.FIVE-1,open=o,high=h,low=l,close=c))
    return result

def run(module,side='long'):
    rows=series(side)
    seed=[dict(rows[0],close_time=(i+1)*stage.FIVE-1) for i in range(3)]
    state=module.seed_range('TESTUSDT',side,seed,as_of_ms=seed[-1]['close_time'])
    outputs=[]
    for i,bar in enumerate(rows[1:]):
        bar=dict(bar,close_time=(i+4)*stage.FIVE-1)
        state=module.advance(state,bar,as_of_ms=bar['close_time']);outputs.append(state)
    return state,outputs

class CorrectionGeometryTests(unittest.TestCase):
    def test_entire_leg_survives_last_three_bars(self):
        for side,expected in (('long',9.5),('short',10.5)):
            state,_=run(stage,side)
            self.assertEqual(state.phase,'CLOSED_RETEST_RESUME')
            self.assertEqual(state.completed_correction_extreme,expected)
            self.assertIsNone(state.correction_extreme)
            self.assertEqual(state.last_resume_at,state.last_bar.close_time)

    def test_original_phase_and_setup_identity_unchanged(self):
        for side in ('long','short'):
            _,old=run(legacy,side);_,new=run(stage,side)
            for a,b in zip(old,new):
                for key in ('setup_id','phase','first_cross','failed_at','resume_count','correction_count','peak'):
                    self.assertEqual(getattr(a,key),getattr(b,key))

    def test_geometry_does_not_refresh_on_duplicate(self):
        state,_=run(stage)
        self.assertIs(stage.advance(state,vars(state.last_bar),as_of_ms=state.last_bar.close_time),state)
        future=dict(vars(state.last_bar),close_time=state.last_bar.close_time+stage.FIVE,open=12.2,high=13,low=12,close=12.8)
        next_state=stage.advance(state,future,as_of_ms=future['close_time'])
        self.assertEqual(next_state.completed_correction_extreme,state.completed_correction_extreme)
        self.assertEqual(next_state.last_resume_at,state.last_resume_at)

    def test_missing_correction_geometry_cannot_be_guessed(self):
        _,states=run(stage);broken=replace(states[1],correction_extreme=None)
        next_bar=vars(states[2].last_bar)
        with self.assertRaisesRegex(ValueError,'geometry_missing'):stage.advance(broken,next_bar,as_of_ms=next_bar['close_time'])

    def test_future_bar_not_used(self):
        state,_=run(stage);bar=dict(vars(state.last_bar),close_time=state.last_bar.close_time+stage.FIVE)
        with self.assertRaisesRegex(ValueError,'future'):stage.advance(state,bar,as_of_ms=state.last_bar.close_time)

if __name__=='__main__':unittest.main()
