"""All new owners retained; all closed owners audited, no cherry-picked stops."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_post_clock_epoch_20261017 import analyze,summarize

OLD_PIN='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3'


def audit(old,current):
    if old['epoch_started_at_ms']!=current['epoch_started_at_ms'] or current['observed_at_ms']<=old['observed_at_ms']:
        raise ValueError('same_forward_epoch')
    prior={r['candidate']:r for r in old['owners']}
    now={r['candidate']:r for r in current['owners']}
    if len(now)!=len(current['owners']) or not prior.keys()<=now.keys():raise ValueError('all_previous_owners_required')
    fields=('symbol','side','qty','entry_price','last_price','realized_pnl_usdt','commission_usdt','net_pnl_usdt',
            'outcome','evaluation_eligible','evaluation_reason','plan_hash')
    for cid,olditem in prior.items():
        new=now[cid]
        if new['state']!='CLOSED' or any(new['canonical'].get(k)!=olditem['canonical'].get(k) for k in fields):
            raise ValueError('prior_closed_financial_drift')
    closed=[r for r in current['owners'] if r['state']=='CLOSED']
    checked=analyze(dict(current,owners=closed),expected_count=len(closed))
    fresh_ids=now.keys()-prior.keys()
    delta=[r for r in checked['rows'] if r['candidate'] in fresh_ids]
    pending=[dict(candidate=r['candidate'],symbol=r['owner']['signal_plan']['symbol'],side=r['owner']['signal_plan']['side'],
                  state=r['state'],canonical_closed_present=r['canonical'] is not None,
                  unsent_expiry_evidence=r['owner'].get('unsent_expiry_evidence'),
                  original_quote_clock=r['owner']['binding'].get('quote_clock'))
             for r in current['owners'] if r['candidate'] in fresh_ids and r['state']!='CLOSED']
    return dict(new_closed_rows=delta,new_closed_summary=summarize(delta),all_closed_summary=checked['all_post_repair_account_cash'],
                all_closed_clean=checked['clean_diagnostic'],all_closed_excluded=checked['excluded_diagnostic'],
                all_owners=len(now),previous_closed_unchanged=len(prior),new_owner_count=len(fresh_ids),new_nonclosed=pending,
                state_counts=dict(Counter(r['state'] for r in current['owners'])),
                current_capture_ms=current['observed_at_ms'],consumer_state=current['consumer_state'],orders_enabled=current['orders_enabled'],
                consumer_status_age_ms=current['observed_at_ms']-current['consumer_generated_at_ms'],
                economic_cure_established=False,exchange_requests=0,runtime_changes=0,financial_writes=0,
                exposure_exchange_snapshot_verified=False,baseline_results_not_causal_effect=True)


def main():
    stage=Path('/tmp/successor_post_clock_delta_20261018')
    old_raw=(stage/'baseline.json').read_bytes();current_raw=(stage/'capture.json').read_bytes()
    if hashlib.sha256(old_raw).hexdigest()!=OLD_PIN:raise ValueError('baseline_pin')
    result=audit(json.loads(old_raw),json.loads(current_raw))
    result.update(old_capture_sha256=OLD_PIN,current_capture_sha256=hashlib.sha256(current_raw).hexdigest())
    with (stage/'cash_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':main()
