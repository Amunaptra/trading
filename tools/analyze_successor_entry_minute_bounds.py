"""Conservative Mark-minute upper bounds: can exclude, never prove a missed lock."""
import argparse
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
import gzip
from pathlib import Path
from tools.successor_entry_cash_identity import verify as verify_entry_cash


def upper_bound(side, entry, stop, qty, bar):
    entry, stop, qty = map(D, (entry, stop, qty))
    if side not in ('long', 'short') or qty <= 0:
        raise ValueError('side_and_quantity')
    risk = (entry-stop if side == 'long' else stop-entry) * qty
    if risk <= 0:
        raise ValueError('positive_stop_risk')
    hi, lo = D(bar['high']), D(bar['low'])
    if lo <= 0 or hi < lo:
        raise ValueError('mark_geometry')
    cash = ((hi-entry) if side == 'long' else (entry-lo)) * qty
    # Existing USD1.20 / hard1.20R activations, deliberately BEFORE any fee buffer.
    # Below this lower bound excludes BOTH paths. Above does not prove eligibility.
    floor = min(D('1.20'), D('1.20') * risk)
    return dict(full_entry_minute_favorable_cash_upper_bound=str(cash),
        full_entry_minute_favorable_r_upper_bound=str(cash/risk),
        initial_exchange_stop_risk=str(risk), activation_floor_before_fees=str(floor),
        both_activation_paths_excluded_in_whole_minute=cash < floor,
        missed_lock_proved=False, intra_minute_order_available=False)


def analyze(source, snapshot, peaks, marks):
    if source['expected'] != 5 or source['matched'] != 5 or source['missing']:
        raise ValueError('frozen_five_required')
    ids = {r['candidate'] for r in source['rows']}
    if len(ids) != 5 or len(source['rows']) != 5:
        raise ValueError('duplicate_source')
    by_peak = {r['candidate']: r for r in peaks['rows']}
    by_mark = {r['candidate']: r for r in marks['rows']}
    if set(by_mark) != ids or len(marks['rows']) != 5:
        raise ValueError('whole_mark_scope')
    rows = []
    for source_row in source['rows']:
        cid = source_row['candidate']; cash = source_row['cash']
        owner = snapshot['new_owners'][cid]; peak = by_peak[cid]; mark = by_mark[cid]
        entry = int(datetime.fromisoformat(cash['opened_at']).timestamp()*1000)
        if mark['entry_ms'] != entry or peak['opened_at'] != cash['opened_at']:
            raise ValueError('entry_identity')
        if any(r['symbol'] != cash['symbol'] for r in (owner, peak, mark)):
            raise ValueError('symbol_identity')
        if not mark['ok'] or len(mark['bars']) != 1:
            raise ValueError('complete_mark_minute')
        bar = mark['bars'][0]
        first_peak = int(datetime.fromisoformat(peak['observed_peak']['first_seen_at']).timestamp()*1000)
        if not bar['open_time'] <= entry <= first_peak <= bar['close_time']:
            raise ValueError('whole_tracking_gap_inside_minute')
        brackets = owner['protection_history']
        stops = [r for r in brackets if r['orderType'] == 'STOP_MARKET']
        targets = [r for r in brackets if r['orderType'] == 'TAKE_PROFIT_MARKET']
        if len(stops) != 1 or len(targets) != 1:
            raise ValueError('exact_initial_brackets')
        stop, target = stops[0], targets[0]
        for order in (stop, target):
            if order['symbol'] != cash['symbol'] or not order['reduceOnly'] or order['workingType'] != 'MARK_PRICE':
                raise ValueError('owned_mark_bracket')
        if D(owner['entry_order']['avgPrice']) != D(cash['entry_price']) or D(owner['entry_order']['executedQty']) != D(cash['qty']):
            raise ValueError('actual_fill_identity')
        rows.append(dict(candidate=cid, symbol=cash['symbol'], net=cash['net_pnl_usdt'],
            initial_stop_created_after_entry_ms=stop['createTime']-entry,
            initial_target_created_after_entry_ms=target['createTime']-entry,
            first_tracking_delay_ms=first_peak-entry,
            observed_peak_cash=peak['observed_peak']['peak_pnl_usdt'],
            **upper_bound(cash['side'], cash['entry_price'], stop['triggerPrice'], cash['qty'], bar)))
    return dict(rows=rows, measured=5,
        both_activation_paths_excluded_count=sum(r['both_activation_paths_excluded_in_whole_minute'] for r in rows),
        role='CONSERVATIVE_FULL_MINUTE_ENVELOPE_NOT_COMPLETE_TICKS_OR_ECONOMIC_CURE',
        financial_writes=0, exchange_requests=0, runtime_authority='NONE')


def analyze_lifecycle(source, snapshot, peaks, marks, settings):
    """Exclude threshold contact only with a complete over-inclusive envelope."""
    if source['expected'] != 16 or source['matched'] != 16 or source['missing'] or len(source['rows']) != 16:
        raise ValueError('whole_frozen_sixteen')
    ids = {r['candidate'] for r in source['rows']}
    if len(ids) != 16:
        raise ValueError('duplicate_source')
    by_mark = {r['candidate']: r for r in marks['rows']}
    by_peak = {r['candidate']: r for r in peaks['rows']}
    if set(by_mark) != ids or len(marks['rows']) != 16 or set(by_peak) != ids or len(peaks['rows']) != 16:
        raise ValueError('complete_mark_peak_scope')
    cfg = settings['profit_lock_mirror']
    usd = cfg['usdt_profit_lock']
    # Validate the actual existing 5m profile; do not silently transplant 1h tiers.
    if (not usd['enabled'] or not usd['primary'] or usd.get('require_min_unrealized_r')
            or usd.get('timeframe_tiers', {}).get('5m') or usd.get('tiers')
            or cfg['staged_r_profit_lock'].get('timeframe_tiers', {}).get('5m')
            or cfg['staged_r_profit_lock'].get('tiers')):
        raise ValueError('different_5m_activation_contract')
    fee = D(str(usd['fee_buffer_usdt_by_timeframe'].get('5m', usd['fee_buffer_usdt_by_timeframe']['default'])))
    canonical_cash = {r['successor_candidate_id']: r for r in snapshot['new_rows']}
    rows = []
    for src in source['rows']:
        cid = src['candidate']; cash = src['cash']; owner = snapshot['new_owners'][cid]
        if cash != canonical_cash[cid]:raise ValueError('canonical_cash_identity')
        plan = owner['intent']['source_plan']; mark = by_mark[cid]; peak = by_peak[cid]
        entry_ms = int(datetime.fromisoformat(cash['opened_at']).timestamp() * 1000)
        exit_ms = int(datetime.fromisoformat(cash['closed_at']).timestamp() * 1000)
        if (plan['timeframe'] != '5m' or plan.get('break_even_after_tp1')
                or plan['engine'] != 'cpc_successor_entry_v2'
                or mark['entry_ms'] != entry_ms or mark['exit_ms'] != exit_ms
                or peak['opened_at'] != cash['opened_at'] or peak['closed_at'] != cash['closed_at']
                or any(r['symbol'] != cash['symbol'] for r in (owner, mark, peak))):
            raise ValueError('owner_clock_or_profile_identity')
        start = entry_ms // 60000 * 60000; end = (exit_ms // 60000 + 1) * 60000 - 1
        bars = mark.get('bars', [])
        if (not mark['ok'] or not mark.get('complete_grid') or not bars
                or [b['open_time'] for b in bars] != list(range(start, end + 1, 60000))
                or any(b['close_time'] != b['open_time'] + 59999 for b in bars)):
            raise ValueError('complete_owned_minute_grid_required')
        for b in bars:
            op, hi, lo, cl = (D(str(b[k])) for k in ('open','high','low','close'))
            if not all(v.is_finite() and v > 0 for v in (op,hi,lo,cl)) or lo > min(op,cl) or hi < max(op,cl):
                raise ValueError('mark_ohlc_geometry')
        entry, qty = D(str(cash['entry_price'])), D(str(cash['qty']))
        entry_identity = verify_entry_cash(cash, owner['entry_order'])
        stop = D(plan.get('initial_stop') or plan['stop']); sign = D(1 if cash['side'] == 'long' else -1)
        risk = sign * (entry - stop) * qty
        if risk <= 0 or qty <= 0:
            raise ValueError('positive_original_risk')
        favorable = max(D(b['high']) for b in bars) if sign > 0 else min(D(b['low']) for b in bars)
        bases = {entry, D(owner['entry_order']['avgPrice'])}
        # Cash VWAP and the verified quantized order average need not be identical.
        # An exclusion must survive either representation; no numeric epsilon.
        upper = max(sign * (favorable - basis) * qty for basis in bases)
        floor = min(min(D('1.20') + fee, D('1.20') * sign * (basis - stop) * qty) for basis in bases)
        rows.append(dict(candidate=cid, symbol=cash['symbol'], side=cash['side'], outcome=cash['outcome'],
            net=cash['net_pnl_usdt'], mark_minutes=len(bars), favorable_cash_upper_bound=str(upper),
            activation_cash_floor=str(floor), hard_initial_risk_cash=str(risk), fee_buffer_cash=str(fee),
            both_activation_paths_excluded=upper < floor,
            observed_peak_cash=peak['observed_peak']['peak_pnl_usdt'] if peak['observed_peak'] else None,
            entry_cash_identity=entry_identity, both_entry_representations_bounded=True,
            missed_lock_proved=False, partial_entry_exit_minutes_overincluded=True))
    stops = [r for r in rows if r['outcome'] == 'stop']
    return dict(rows=rows, measured=16, stops=len(stops),
        stop_activation_exclusions=sum(r['both_activation_paths_excluded'] for r in stops),
        role='COMPLETE_MINUTE_ENVELOPE_CAN_EXCLUDE_NOT_PROVE_MISSED_LOCK_OR_FILL',
        no_intrabar_order=True, economic_cure=False, financial_writes=0, exchange_requests=0, runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for name in ('source','snapshot','peaks','marks','output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--followup-lifecycle',action='store_true')
    p.add_argument('--settings',type=Path)
    a=p.parse_args();names=('source','snapshot','peaks','marks')
    raw={n:getattr(a,n).read_bytes() for n in names}
    if a.source.suffix == '.gz':raw['source']=gzip.decompress(raw['source'])
    if a.followup_lifecycle:
        raw['settings']=a.settings.read_bytes()
        if hashlib.sha256(raw['settings']).hexdigest()!='a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690':
            raise ValueError('frozen_settings_hash')
        if (json.loads(raw['marks'])['source_sha256']!=hashlib.sha256(raw['source']).hexdigest()
                or json.loads(raw['peaks'])['current_sha256']!=hashlib.sha256(raw['snapshot']).hexdigest()):
            raise ValueError('source_capture_crosslink')
        out=analyze_lifecycle(*(json.loads(raw[n]) for n in names),json.loads(raw['settings']))
    else:out=analyze(*(json.loads(raw[n]) for n in names))
    out['input_sha256']={n:hashlib.sha256(b).hexdigest() for n,b in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(out))


if __name__ == '__main__':main()
