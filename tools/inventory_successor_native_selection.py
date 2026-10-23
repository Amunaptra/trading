"""Cold native selection lineage inventory. No payoff model or policy edits."""
import argparse,hashlib,json
from collections import Counter
from pathlib import Path
from tools.read_successor_committed_window import scan

def identity(symbol,side,close):
    return hashlib.sha256(json.dumps(['cpc_successor_entry_v2',symbol,side,close],sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()

class Inventory:
    def __init__(self,closes=None):
        self.patterns={};self.jobs={};self.counts=Counter();self.duplicates=0
        self.closes=closes
    def visit(self,event):
        kind=event.get('kind');self.counts[kind]+=1
        close=event.get('close_time') if kind=='PATTERN_EVALUATION' else event.get('result',{}).get('close_time')
        if self.closes is not None and close not in self.closes:return
        if kind=='PATTERN_EVALUATION':
            symbol,close=event['symbol'],event['close_time']
            if type(close) is not int or close%300000!=299999:raise ValueError('original_close_invalid')
            versions={k:event.get(k) for k in ('membership_sha256','policy_sha256','entry_policy_sha256')}
            for side in ('long','short'):
                result=event['results'].get(side)
                if result is None:continue
                if result.get('work_close_time',close)!=close:raise ValueError('work_close_mismatch')
                key=(symbol,side,close,json.dumps(versions,sort_keys=True))
                row=dict(candidate_id=identity(symbol,side,close),symbol=symbol,side=side,close_time=close,
                         recorded_at_ms=event['recorded_at_ms'],versions=versions,result=result,
                         market_admission=event.get('market_admission'))
                if key in self.patterns:
                    previous=self.patterns[key]
                    if previous['result']!=row['result'] or previous['market_admission']!=row['market_admission']:
                        raise ValueError('same_identity_changed_evaluation')
                    self.duplicates+=1
                else:self.patterns[key]=row
        elif kind=='MARKET_JOB_RESULT':
            row=event['result'];key=row['job_id']
            if key in self.jobs and self.jobs[key]!=row:raise ValueError('market_job_result_conflict')
            self.jobs[key]=row
        if len(self.patterns)>200000 or len(self.jobs)>20000:raise ValueError('retained_control_bound')
    def export(self):
        patterns=list(self.patterns.values());jobs=list(self.jobs.values())
        by_window={}
        for j in jobs:by_window.setdefault((j['symbol'],j['close_time']),[]).append(j)
        for p in patterns:
            p['market_results']=[dict(job_id=j['job_id'],status=j['status'],reason_codes=j.get('reason_codes',[]),
                                     join=j.get('joins',{}).get(p['side']))
                                 for j in by_window.get((p['symbol'],p['close_time']),[])]
        return dict(patterns=patterns,job_results=jobs,event_counts=dict(self.counts),
                    same_evaluation_duplicates=self.duplicates,
                    status_counts=dict(Counter(p['side']+'_'+p['result']['status'] for p in patterns)),
                    pattern_observed_counts=dict(Counter(p['side']+'_'+p['result']['status'] for p in patterns if p['result'].get('pattern_observed') is True)),
                    linkage_scope='symbol_close_to_job_is_descriptive_not_full_plan_hash_proof')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--parent',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--all170-reports',type=Path);a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.parent.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='89c3dc207f864a6e287e05d3855341acecc3b22bca8e791a76168786f12a1e59':raise ValueError('parent_hash')
    head=json.loads(raw)['proof']['captured_head'];actual=[]
    if a.all170_reports:
        from tools.analyze_successor_market_component import SOURCES
        for name,(count,expected) in SOURCES.items():
            source=(a.all170_reports/name).read_bytes()
            if hashlib.sha256(source).hexdigest()!=expected:raise ValueError('pinned_actual_source:'+name)
            rows=json.loads(source)['rows']
            if len(rows)!=count:raise ValueError('actual_source_count')
            actual.extend(rows)
        if len(actual)!=170 or len({x['candidate'] for x in actual})!=170:raise ValueError('actual_cohort_identity')
    closes={int(x['pattern']['work_close_time']) for x in actual} if actual else None
    inv=Inventory(closes)
    from datetime import datetime,timezone
    start=datetime.fromtimestamp(min(closes)/1000,timezone.utc).date().isoformat() if closes else head['head']['day']
    print(json.dumps(dict(start=start,cohort_clocks=len(closes or []),max_retained_controls=200000)),flush=True)
    proof=scan(a.root,start,inv.visit,captured=head,max_days=7 if closes else 0,max_bytes=5*1024**3 if closes else 64*1024**2)
    result=dict(schema='SuccessorNativeSelectionInventoryV1',scope='SAME_CLOCK_CONTROLS_FOR_FROZEN_ACTUAL170' if actual else 'LAST_CAPTURED_DAY_ONLY_NOT_ALL170',
                runtime_authority='NONE',economic_cure='OPEN',proof=proof,**inv.export())
    if actual:
        matches=[]
        for row in actual:
            candidates=[x for x in result['patterns'] if x['candidate_id']==row['candidate']]
            exact=[x for x in candidates if x['result']==row['pattern']]
            matches.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
                                identity_matches=len(candidates),exact_original_pattern_matches=len(exact),
                                quality='EXACT_NATIVE_SOURCE' if len(exact)==1 else 'UNKNOWN_OR_AMBIGUOUS'))
        result['actual_lineage']=matches
        result['actual_lineage_quality']=dict(Counter(x['quality'] for x in matches))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as out:json.dump(result,out,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('patterns','job_results','proof')}))

if __name__=='__main__':main()
