"""All native first observations -> causal failure events, never live orders."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from tools.analyze_successor_historical_aggressor_flow import archive
from tools.analyze_successor_historical_price_layer import SYMBOLS,sha

FIVE=300000
MODES=('FIXED_2R','ORIGINAL_BASE_OPPOSITE_BOUNDARY')


def original_touch(candidate,future):
    stop=D(str(candidate['stop']));target=D(str(candidate['target']));side=candidate['side']
    for b in future:
        sl=b['low']<=stop if side=='long' else b['high']>=stop
        tp=b['high']>=target if side=='long' else b['low']<=target
        if sl or tp:
            return dict(state='SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST',touch_close=b['close_time'],
                observation_contract='PUBLIC_TOUCH_BEFORE_CLOSED_FAILURE_NOT_DEMO_FILL_PROOF')
    return dict(state='NO_ORIGINAL_TOUCH_YET')


def identity(candidate):
    return hashlib.sha256(json.dumps([candidate[k] for k in ('symbol','side','decision_time','signal_close_time')],separators=(',',':')).encode()).hexdigest()


def observe(candidate,bars,index,decision_index):
    if candidate['side'] not in ('long','short'):raise ValueError('side_invalid')
    side=candidate['side'];sign=D(1 if side=='long' else -1);clock=candidate['signal_close_time']
    result=dict(candidate_id=identity(candidate),symbol=candidate['symbol'],original_side=side,
        original_signal_close=clock,original_decision_time=candidate['decision_time'],
        original_route=candidate['route'],native_paths=candidate['paths'],
        status='NO_FAILURE_WITHIN_BOUND',observation_bars=0)
    if decision_index<11 or index<=decision_index or bars[index]['close_time']!=clock or bars[decision_index]['close_time']!=candidate['decision_time']:
        raise ValueError('native_prefix_clock_invalid')
    base=bars[decision_index-11:decision_index+1]
    if any(b['close_time']-a['close_time']!=FIVE for a,b in zip(base,base[1:])):raise ValueError('base_gap')
    low=min(b['low'] for b in base);high=max(b['high'] for b in base)
    level=high if side=='long' else low
    if float(level)!=candidate['frozen_level'] or float(bars[index]['close'])!=candidate['reference']:
        raise ValueError('native_price_conflict')
    expected=clock+FIVE
    for step in range(1,13):
        if index+step>=len(bars):return dict(result,status='RIGHT_CENSORED_BEFORE_FAILURE')
        row=bars[index+step]
        if row['close_time']!=expected:return dict(result,status='HISTORY_GAP_BEFORE_FAILURE')
        expected+=FIVE;result['observation_bars']=step
        if sign*(row['close']-level)>0:continue
        excursion=bars[index:index+step+1]
        opposite='short' if side=='long' else 'long';entry=row['close']
        stop=max(b['high'] for b in excursion) if opposite=='short' else min(b['low'] for b in excursion)
        event_id=hashlib.sha256(json.dumps([result['candidate_id'],'FIRST_CLOSED_FAILURE',row['close_time']],separators=(',',':')).encode()).hexdigest()
        return dict(result,status='FAILURE_OBSERVED',failure_id=event_id,failure_close=row['close_time'],
            side=opposite,entry=str(entry),stop=str(stop),original_base_low=str(low),original_base_high=str(high),
            frozen_breakout_level=str(level),failure_index=index+step,
            original_touch_by_failure_close=original_touch(candidate,bars[index+1:index+step+1]))
    return result


def plan(event,mode):
    if event['status']!='FAILURE_OBSERVED' or mode not in MODES:raise ValueError('event_or_mode_invalid')
    side=event['side'];sign=D(1 if side=='long' else -1);entry=D(event['entry']);stop=D(event['stop'])
    risk=sign*(entry-stop)
    result=dict(geometry=mode,side=side,entry=str(entry),stop=str(stop),risk=str(risk),status='PLAN_OBSERVED')
    if risk<=0:return dict(result,status='INVALID_RISK')
    target=entry+sign*2*risk if mode=='FIXED_2R' else D(event['original_base_high' if side=='long' else 'original_base_low'])
    reward=sign*(target-entry)
    if reward<=0:return dict(result,status='ORIGINAL_BASE_TARGET_NOT_FORWARD')
    return dict(result,target=str(target),gross_target_r=str(reward/risk),failure_id=event['failure_id'],
        signal_close=event['failure_close'],visibility_assumption_ms=event['failure_close']+1)


def follow(p,bars,index):
    result=dict(p,path_state=p['status'],observed_bars=0,ideal_resolved_r=None)
    if p['status']!='PLAN_OBSERVED':return result
    side=p['side'];stop=D(p['stop']);target=D(p['target']);expected=p['signal_close']+FIVE
    for step in range(1,25):
        if index+step>=len(bars):return dict(result,path_state='RIGHT_CENSORED')
        b=bars[index+step]
        if b['close_time']!=expected:return dict(result,path_state='HISTORY_GAP_FORWARD')
        expected+=FIVE;result['observed_bars']=step
        sl=b['low']<=stop if side=='long' else b['high']>=stop
        tp=b['high']>=target if side=='long' else b['low']<=target
        if not(sl or tp):continue
        gap=(b['open']<=stop or b['open']>=target) if side=='long' else (b['open']>=stop or b['open']<=target)
        state='GAP_TOUCH_NOT_FILL' if gap else 'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST'
        return dict(result,path_state=state,touch_close=b['close_time'],
            ideal_resolved_r=str(D(-1) if sl else D(p['gross_target_r'])) if state in ('STOP_FIRST','TARGET_FIRST') else None)
    return dict(result,path_state='NO_TOUCH')


def summarize(events):
    states=Counter(e['status'] for e in events);groups=defaultdict(list);sources=defaultdict(Counter)
    for e in events:
        for scope,label in (('overall','ALL'),('month',e['month']),('symbol',e['symbol'])):
            sources[(scope,label,e['original_side'],e['original_route'])][e['status']]+=1
        for row in e.get('plans',[]):
            for scope,label in (('overall','ALL'),('month',e['month']),('symbol',e['symbol'])):
                groups[(scope,label,e['side'],row['geometry'])].append(row)
    return dict(source_states=dict(states),original_touches_by_failure_close=dict(Counter(e['original_touch_by_failure_close']['state'] for e in events if e['status']=='FAILURE_OBSERVED')),
        source_groups=[dict(scope=k[0],label=k[1],original_side=k[2],original_route=k[3],states=dict(v)) for k,v in sorted(sources.items())],
        groups=[dict(scope=k[0],label=k[1],side=k[2],geometry=k[3],n=len(v),
        states=dict(Counter(r['path_state'] for r in v)),resolved=sum(r['ideal_resolved_r'] is not None for r in v),
        ideal_resolved_sum_r=str(sum((D(r['ideal_resolved_r']) for r in v if r['ideal_resolved_r'] is not None),D(0)))) for k,v in sorted(groups.items())])


def main():
    p=argparse.ArgumentParser()
    for k in ('root','native','native-summary','contract','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.native_summary.read_bytes();summary=json.loads(raw);mr=(a.native/'manifest.json').read_bytes();manifest=json.loads(mr)
    if hashlib.sha256(mr).hexdigest()!=summary['manifest_sha256'] or manifest!=summary['source_manifest']:raise ValueError('published_manifest_conflict')
    if manifest['errors'] or not manifest['all_declared_symbols_completed'] or {r['symbol'] for r in manifest['results']}!=set(SYMBOLS):raise ValueError('population_incomplete')
    events=[];proofs=[];raw_count=0
    for item in manifest['results']:
        path=a.native/(item['symbol']+'.json')
        if path.stat().st_size>64*1024**2 or sha(path)!=item['sha256']:raise ValueError('native_hash_or_bound')
        native=json.loads(path.read_bytes());rows=native['rows'];raw_count+=len(rows)
        if native['symbol']!=item['symbol'] or len(rows)!=item['structural_candidates']:raise ValueError('candidate_count')
        bars,proof=archive(a.root,item['symbol'],native['archive_proof']);clocks={b['close_time']:i for i,b in enumerate(bars)};seen=set()
        for c in sorted(rows,key=lambda r:r['signal_close_time']):
            key=(c['symbol'],c['side'],c['decision_time'])
            if c['symbol']!=item['symbol']:raise ValueError('foreign_candidate')
            if key in seen:continue
            seen.add(key)
            try:e=observe(c,bars,clocks[c['signal_close_time']],clocks[c['decision_time']])
            except (ValueError,KeyError) as exc:e=dict(candidate_id=identity(c),symbol=c['symbol'],original_side=c['side'],original_route=c['route'],status='SOURCE_UNAVAILABLE',reason=str(exc),native_paths=c['paths'])
            e['month']=datetime.fromtimestamp(c['signal_close_time']/1000,timezone.utc).strftime('%Y-%m')
            if e['status']=='FAILURE_OBSERVED':e['plans']=[follow(plan(e,m),bars,e['failure_index']) for m in MODES]
            events.append(e)
        if sha(path)!=item['sha256']:raise ValueError('native_file_changed')
        proofs.append(dict(symbol=item['symbol'],native_sha256=item['sha256'],archive_proof=proof))
        print(json.dumps(dict(symbol=item['symbol'],completed=True,retained_first=len(seen))),flush=True)
    if raw_count!=summary['raw_observations'] or len(events)!=summary['first_eligible_hour_side_observations'] or len({e['candidate_id'] for e in events})!=len(events):raise ValueError('population_parity')
    result=dict(events=events,**summarize(events),proofs=proofs,raw_native_observations=raw_count,source_denominator=len(events),
        native_summary_sha256=hashlib.sha256(raw).hexdigest(),native_manifest_sha256=hashlib.sha256(mr).hexdigest(),
        contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),threshold_search=False,
        economic_validation=False,portfolio_simulated=False,authenticated_receipts=False,exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(denominator=len(events),states=result['source_states'],sha256=sha(a.output))),flush=True)


if __name__=='__main__':main()
