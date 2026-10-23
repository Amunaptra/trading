"""Outcome-complete LOCAL frozen capture chain; no production or market reads."""
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_post_clock_epoch_20261017 import analyze as verify

PACK=Path('data_lake/research/successor_risk_exit_math_20261019_v1')
HEAD='heartbeat_20261019T1209_v1.json'
PIN='677b2e585775139b7e0779fca3f211af634245b58096d49790215ed597db4605'

def analyze_chain(chain):
    owners={}
    for capture in chain:
        for row in capture['owners']:owners[row['candidate']]=row
    head=chain[-1]
    states=Counter(row['state'] for row in owners.values())
    assert dict(states)==head['complete_owner_state_counts'],(states,head['complete_owner_state_counts'])
    closed=[r for r in owners.values() if r['state']=='CLOSED']
    output=[]
    for row in closed:
        canonical=row['canonical']
        assert canonical and canonical['status']=='closed'
        item=dict(candidate=row['candidate'],symbol=canonical['symbol'],side=canonical['side'],
            entry_time_ms=row['owner']['entry_order']['time'],
            outcome=canonical['outcome'],evaluation_eligible=canonical['evaluation_eligible'],
            gross=canonical['realized_pnl_usdt'],fees=canonical['commission_usdt'],
            net=canonical['net_pnl_usdt'],trigger_decomposition_verified=False)
        try:
            checked=verify(dict(head,owners=[row]),expected_count=1)['rows'][0]
            item.update(trigger_decomposition_verified=True,
                trigger_reference_gross=str(D(checked['gross'])-D(checked['exit_fill_minus_owned_trigger_cash'])),
                fill_difference=checked['exit_fill_minus_owned_trigger_cash'])
        except (ValueError,KeyError,TypeError,AssertionError) as exc:
            item['unresolved_decomposition_reason']=type(exc).__name__+':'+str(exc)[:160]
        output.append(item)
    def group(rows):
        known=[r for r in rows if r['net'] is not None]
        checked=[r for r in rows if r['trigger_decomposition_verified']]
        return dict(count=len(rows),net_known_count=len(known),
            retained_net_excluding_funding=str(sum((D(r['net']) for r in known),D(0))),
            unresolved_cash_candidates=[r['candidate'] for r in rows if r['net'] is None],
            verified_trigger_count=len(checked),
            verified_trigger_reference_gross=str(sum((D(r['trigger_reference_gross']) for r in checked),D(0))),
            verified_fill_difference=str(sum((D(r['fill_difference']) for r in checked),D(0))),
            verified_fees=str(sum((D(r['fees']) for r in checked),D(0))),
            verified_actual_net=str(sum((D(r['net']) for r in checked),D(0))))
    groups={'all_closed':group(output),'clean_closed':group([r for r in output if r['evaluation_eligible']]),
            'excluded_closed':group([r for r in output if not r['evaluation_eligible']])}
    for name in sorted({r['outcome'] for r in output}):
        groups['outcome_'+name]=group([r for r in output if r['outcome']==name])
    groups['sealed_window_closed_entries_to_date']=group([r for r in output
        if 1792281600000<=r['entry_time_ms']<1792972800000])
    # Current UI epoch independently verified against the live recording-only
    # display policy; this subset is not the wider technical or sealed cohort.
    groups['current_ui_epoch_all_closed']=group([r for r in output
        if r['entry_time_ms']>=1792337525306])
    groups['current_ui_epoch_clean_closed']=group([r for r in output
        if r['entry_time_ms']>=1792337525306 and r['evaluation_eligible']])
    return dict(asof=head['captured_at'],owner_states=dict(states),closed_count=len(closed),rows=output,
        groups=groups,all_outcomes_open_unknown_incidents_retained=True,
        unresolved_trigger_candidates=[r['candidate'] for r in output if not r['trigger_decomposition_verified']],
        matched_quote_evidence_available_only_for_previously_frozen_case_packets=True,
        trigger_difference_not_automatically_spread_or_software_cause=True,
        trigger_reference_not_executable_counterfactual=True,no_threshold_fit=True,
        full_sealed_window_complete=False,economic_cure_established=False,
        exchange_requests=0,production_reads=0,production_changes=0)

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=PACK/'exit_cash_population_20261019T1209_v1.json')
    args=parser.parse_args()
    paths=[PACK/'capture.json',*sorted(PACK.glob('heartbeat_*_v1.json')),
           PACK/'recorder_repair_before_20261019_v1.json',PACK/'recorder_repair_after_20261019_v1.json']
    assert len(paths)<=32
    documents={}
    for path in paths:
        raw=path.read_bytes();assert len(raw)<=16*1024**2
        documents[hashlib.sha256(raw).hexdigest()]=(path.name,json.loads(raw))
    head_raw=(PACK/HEAD).read_bytes();assert hashlib.sha256(head_raw).hexdigest()==PIN
    chain=[];receipts=[];pin=PIN
    while pin:
        assert len(chain)<32
        name,doc=documents[pin]
        chain.append(doc);receipts.append(dict(file=name,sha256=pin))
        pin=doc.get('previous_capture_sha256')
    result=analyze_chain(list(reversed(chain)))
    result['capture_chain']=list(reversed(receipts))
    destination=args.output
    assert destination.parent==PACK
    with destination.open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','capture_chain')},indent=2))

if __name__=='__main__':main()
