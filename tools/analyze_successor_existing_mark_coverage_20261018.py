"""Public 1s observations are neither Demo Mark nor exhaustive tick history."""
from decimal import Decimal as D
import hashlib
import json
import math
from pathlib import Path

PACK=Path('data_lake/research/successor_recent_public_paths_20261018_v1')


def analyze(capture,owners):
    if capture['source']!='binance_usdm_public_markPrice_1s' or capture['environment']!='PUBLIC_NOT_DEMO':
        raise ValueError('public_mark_identity_required')
    rows=capture['rows']
    if len(rows)!=10 or len({r['candidate'] for r in rows})!=10:raise ValueError('whole_frozen_ten_required')
    results=[]
    for row in rows:
        owner=owners[row['candidate']];plan=owner['signal_plan']
        if (row['symbol']!=owner['symbol'] or row['side']!=plan['side']
            or row['entry_ms']!=owner['entry_order']['time']
            or row['exit_ms']!=max(o['time'] for o in owner['exit_orders'])):
            raise ValueError('owner_clock_identity')
        legs=[p for p in owner['protection_history'] if p['clientAlgoId'].startswith('v4stop_')]
        if len(legs)!=1 or legs[0]['workingType']!='MARK_PRICE':raise ValueError('original_owned_mark_stop_required')
        stop=D(legs[0]['triggerPrice']);sign=D(1 if row['side']=='long' else -1)
        records=row['records'];prior=None
        for record in records:
            if len(record)!=4:raise ValueError('record_shape')
            event,received,price,sequence=record
            if (type(event)is not int or type(received)is not int or type(sequence)is not int
                or not row['entry_ms']<event<=row['exit_ms'] or received>capture['observed_at_ms']
                or received<event-1000 or not math.isfinite(price) or price<=0
                or prior is not None and (event<=prior[0] or sequence<=prior[3])):
                raise ValueError('record_clock_order_price')
            prior=record
        result=dict(candidate=row['candidate'],symbol=row['symbol'],outcome=row['outcome'],records=len(records),
                    coverage_state='NO_RECORDS_IN_EXACT_HOT_WINDOW',owned_stop=str(stop),
                    stop_touched=None,first_touch_ms=None,observed_price_min=None,observed_price_max=None,
                    full_tick_coverage=False,demo_trigger_audit=False,public_not_demo=True)
        if records:
            touches=[r for r in records if sign*(D(str(r[2]))-stop)<=0]
            result.update(coverage_state='OBSERVED_PUBLIC_1S_SAMPLES',stop_touched=bool(touches),
                first_touch_ms=touches[0][0] if touches else None,
                first_touch_before_demo_exit_ms=row['exit_ms']-touches[0][0] if touches else None,
                touch_observations=len(touches),first_event_after_entry_ms=records[0][0]-row['entry_ms'],
                last_event_before_exit_ms=row['exit_ms']-records[-1][0],
                max_observed_gap_ms=max((b[0]-a[0] for a,b in zip(records,records[1:])),default=None),
                observed_price_min=str(min(D(str(r[2])) for r in records)),
                observed_price_max=str(max(D(str(r[2])) for r in records)))
        results.append(result)
    return dict(rows=results,unknown_hot_windows=sum(not r['records'] for r in rows),
                independent_public_stop_contact_cases=sum(r['stop_touched'] is True for r in results),
                absence_is_not_global_history_proof=True,public_clocks_not_verified_demo_clock_sync=True,
                economic_cure_established=False,exchange_requests=0,runtime_changes=0,financial_writes=0)


def main():
    raw=(PACK/'existing_mark_coverage_v1.json').read_bytes();capture=json.loads(raw)
    manifest=json.loads((PACK/'manifest.json').read_bytes());owners={}
    for group in manifest['groups']:
        group_raw=(PACK/group['name']/'capture.json').read_bytes()
        if hashlib.sha256(group_raw).hexdigest()!=group['capture_sha256']:raise ValueError('frozen_group_pin')
        owners.update({r['candidate']:r['owner'] for r in json.loads(group_raw)['owners']})
    output=analyze(capture,owners);output['capture_sha256']=hashlib.sha256(raw).hexdigest()
    with (PACK/'existing_mark_analysis_v1.json').open('x') as stream:json.dump(output,stream,indent=2,sort_keys=True)
    print(json.dumps(output,indent=2))


if __name__=='__main__':main()
