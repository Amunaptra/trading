"""Full birth prefix and independent boundary-transition replay from saved prices."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tools.probe_successor_inner_recovery import seal
from tools.analyze_successor_inner_recovery_cohort import ARCHIVE_SHA,archive_digest


def main():
    p=argparse.ArgumentParser()
    for key in ('archive','local','nas','output'):p.add_argument('--'+key,type=Path,required=True)
    args=p.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('archive','local','nas')}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()};data={k:json.loads(v) for k,v in raw.items()}
    if hashes['archive']!=ARCHIVE_SHA or data['local']!=data['nas']:raise ValueError('full_platform_and_archive_pin')
    archive=data['archive'];result=data['nas'];clocks={s:{r['close_time']:i for i,r in enumerate(rows)} for s,rows in archive['histories'].items()}
    phases=[];ids=set()
    for item in result['events']:
        birth=item['birth'];event=birth['event'];symbol=birth['symbol'];side=event['side'];eid=event['event_id']
        if eid in ids:raise ValueError('duplicate_birth')
        ids.add(eid);rows=archive['histories'][symbol];index=clocks[symbol][event['born_at']]
        if rows[index]['received_at_ms']!=birth['observed_at']:raise ValueError('birth_actual_receipt_clock')
        observed=seal(symbol,side,rows[:index+1],as_of_ms=birth['observed_at'])['event']
        if observed is None or json.loads(json.dumps(asdict(observed)))!=event:raise ValueError('full_causal_birth_prefix')
        phase=event['phase'];trigger=None;transition_clock=None
        if phase=='PENDING_INNER_RECOVERY':
            for row in rows[index+1:]:
                low,high,close=(float(row[k]) for k in ('low','high','close'))
                stop=low<=event['stop'] if side=='long' else high>=event['stop']
                target=high>=event['target'] if side=='long' else low<=event['target']
                crossed=close>event['inner'] if side=='long' else close<event['inner']
                if stop and target:phase='PRE_TRIGGER_BOTH_BOUNDARIES_UNKNOWN_ORDER'
                elif stop:phase='PRE_TRIGGER_STOP_INVALIDATED'
                elif target:phase='PRE_TRIGGER_TARGET_REVISITED'
                elif crossed:phase='FIRST_INNER_RECLAIM_OBSERVED_NOT_ENTRY_AUTHORITY';trigger=row['close_time']
                else:continue
                transition_clock=row['received_at_ms'];break
        expected='CENSORED_PENDING_AT_ARCHIVE_END' if phase=='PENDING_INNER_RECOVERY' else phase
        if item['end_state']!=expected or item['latest']['trigger_at']!=trigger:raise ValueError('independent_phase_path')
        for key in ('event_id','symbol','side','turns','inner','stop','target','born_at'):
            if item['latest'][key]!=event[key]:raise ValueError('geometry_identity_changed')
        if transition_clock is not None:
            updates=[r for r in result['records'] if r['kind']=='EVENT_PHASE' and r['event']['event_id']==eid]
            if len(updates)!=1 or updates[0]['observed_at']!=transition_clock or updates[0]['event']['phase']!=phase:
                raise ValueError('transition_receipt_clock')
        phases.append(expected)
    if len(ids)!=result['births'] or dict(Counter(phases))!=result['end_states']:raise ValueError('full_birth_denominator')
    proof=dict(input_hashes=hashes,all522_45414_full_parsed_platform_exact=True,
        all199_original_causal_birth_prefixes_exact=True,all199_independent_pretrigger_price_paths_and_clocks_exact=True,
        economic_validation=False,actual_fill_or_cost_validation=False,raw_journal_rescan=False,
        financial_writes=0,exchange_requests=0)
    with args.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
