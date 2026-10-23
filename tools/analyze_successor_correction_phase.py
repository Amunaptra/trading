"""All-seed matched phase diagnostic, including never-crossing corrections."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1 import correction_phase_v3 as m
from tools.analyze_successor_motif_payoff import validate_history, follow

GEOMETRIES = ('COMMON_ORIGIN', 'PHASE_THREE_BAR')


def phase_plan(seed, history, index, phase, geometry):
    if geometry not in GEOMETRIES or phase not in ('CONFIRMATION', 'CROSS'):
        raise ValueError('unknown_phase_geometry')
    row = history[index]; side = seed['side']; sign = D(1 if side == 'long' else -1)
    expected = seed['confirmed_at'] if phase == 'CONFIRMATION' else seed['first_cross']
    if row['close_time'] != expected or index < 2:
        raise ValueError('phase_clock_or_prefix')
    if max(seed[k]['confirmed_at'] for k in ('origin','boundary')) > expected:
        raise ValueError('future_seed_confirmation')
    entry = D(str(row['close']))
    stop = (D(str(seed['origin']['price'])) if geometry == 'COMMON_ORIGIN' else
            (min if side == 'long' else max)(D(str(b['low' if side == 'long' else 'high']))
                                            for b in history[index-2:index+1]))
    risk = sign*(entry-stop)
    if risk <= 0:
        raise ValueError('nonpositive_phase_risk')
    return dict(event_id=seed['identity'], side=side, phase=phase, geometry=geometry,
                signal_close=row['close_time'], received_at_ms=row['received_at_ms'],
                reference=str(entry), stop=str(stop), risk=str(risk), target=str(entry+sign*2*risk),
                invalidated_before_signal=geometry == 'COMMON_ORIGIN' and seed['origin_wick_touched'],
                source_receipt_origin=row['receipt_origin'])


def analyze_history(symbol, history):
    state = m.create(symbol); records = {}
    for i, bar in enumerate(history):
        state = m.advance(state, bar, as_of_ms=bar['received_at_ms'])
        for event in state.events:
            seed = event['owner']; identity = seed['identity']
            if event['kind'] == 'SEED_CONFIRMED':
                if identity in records: raise ValueError('duplicate_seed')
                records[identity] = dict(symbol=symbol, seed=seed, terminal_status=seed['status'], phases=[])
            record = records[identity]
            if event['kind'] in ('SEED_CONFIRMED', 'SEED_CROSSED'):
                phase = 'CONFIRMATION' if event['kind'] == 'SEED_CONFIRMED' else 'CROSS'
                for geometry in GEOMETRIES:
                    try:
                        plan = phase_plan(seed, history, i, phase, geometry)
                    except ValueError as exc:
                        record['phases'].append(dict(phase=phase,geometry=geometry,state='UNAVAILABLE_GEOMETRY',
                                                     reason=str(exc),ideal_gross_r=None,stress_10bp_r=None))
                    else: record['phases'].append(follow(plan, history[i+1:i+25]))
            if event['kind'] != 'SEED_CONFIRMED':
                record.update(terminal_status=seed['status'], terminal_at=event['at'])
    for seed in (state.long, state.short):
        if seed and seed.status == 'PENDING':
            records[seed.identity]['terminal_status'] = 'WINDOW_END_PENDING'
    return list(records.values())


def summarize(records):
    groups=[];paired=[]
    for side in ('all','long','short'):
        subset=[r for r in records if side=='all' or r['seed']['side']==side]
        for terminal in ['all',*sorted({r['terminal_status'] for r in subset})]:
            selected=[r for r in subset if terminal=='all' or r['terminal_status']==terminal]
            for phase in ('CONFIRMATION','CROSS'):
                for geometry in GEOMETRIES:
                    rows=[p for r in selected for p in r['phases'] if p['phase']==phase and p['geometry']==geometry]
                    resolved=[p for p in rows if p['ideal_gross_r'] is not None]
                    groups.append(dict(side=side,terminal_status=terminal,phase=phase,geometry=geometry,
                        seed_denominator=len(selected),phase_available=len(rows),states=dict(Counter(p['state'] for p in rows)),
                        resolved=len(resolved),ideal_mean_r=str(sum((D(p['ideal_gross_r']) for p in resolved),D(0))/len(resolved)) if resolved else None,
                        stress_10bp_mean_r=str(sum((D(p['stress_10bp_r']) for p in resolved),D(0))/len(resolved)) if resolved else None))
        for geometry in GEOMETRIES:
            pairs=[]
            for r in subset:
                p={p['phase']:p for p in r['phases'] if p['geometry']==geometry}
                if len(p)==2 and all(p[k]['ideal_gross_r'] is not None for k in p):pairs.append(p)
            paired.append(dict(side=side,geometry=geometry,common_resolved=len(pairs),
                transitions=dict(Counter(p['CONFIRMATION']['state']+'->'+p['CROSS']['state'] for p in pairs))))
    return dict(seeds=len(records),terminal_states=dict(Counter(r['terminal_status'] for r in records)),groups=groups,paired=paired)


def main():
    p=argparse.ArgumentParser()
    for name in ('archive','proof','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.archive.stat().st_size>96*1024**2:raise ValueError('cold_bound')
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    source_hash=sha(a.archive);archive=json.loads(a.archive.read_bytes());proof=json.loads(a.proof.read_bytes())
    if (proof['archive_file_sha256']!=source_hash or not proof['archive_reconstruction_verified']
        or archive['unavailable'] or not archive['proof']['terminal_head_verified']):raise ValueError('verified_archive_required')
    rows=[]
    for symbol,history in sorted(archive['histories'].items()):
        validate_history(symbol,history,archive['saved_at_ms']);rows.extend(analyze_history(symbol,history))
    assert sha(a.archive)==source_hash
    result=dict(rows=rows,summary=summarize(rows),source_hashes=dict(archive=source_hash,proof=sha(a.proof),contract=sha(a.contract),
        observer=sha(Path(m.__file__)),root=sha(Path(m.root.__file__)),runner=sha(Path(__file__))),
        economic_validation=False,threshold_search=False,runtime_authority='NONE',execution_authority='NONE',
        financial_writes=0,exchange_requests=0,scope='ALL_SEED_PRICE_TOUCH_NOT_NATIVE_ENTRY_OR_NET_PORTFOLIO_EXPECTANCY')
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result['summary'].items() if k!='groups'}))


if __name__=='__main__':main()
