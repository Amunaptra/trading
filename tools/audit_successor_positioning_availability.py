"""Existing OI receipts before exact source clock; no signal/gate/API mutation."""
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def canonical(row):return json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def measure(row,observations):
    p=row['pattern'];cutoff=p['as_of_ms'];symbol=row['symbol'];eligible=defaultdict(list)
    for r in observations:
        if r['symbol']!=symbol:raise ValueError('foreign_symbol')
        if r['period_end_ms']<=cutoff and r['received_at_ms']<=cutoff:eligible[r['period_end_ms']].append(r)
    base=dict(candidate=row['candidate'],symbol=symbol,side=row['side'],outcome=row['outcome'],
        source_as_of_ms=cutoff,hourly_receipt_cutoff_ms=row['context']['receipt_cutoff_ms'],
        source_role='NOT_CONSUMED_BY_NATIVE_ENTRY_COLD_AVAILABILITY_ONLY')
    if not eligible:return dict(base,state='NO_CAUSAL_OI_RECEIPT',zero_not_imputed=True)
    latest=max(eligible);needed=list(range(latest-1800000,latest+1,300000));missing=[t for t in needed if t not in eligible]
    conflicts=[t for t in needed if t in eligible and len({(r['sum_open_interest'],r['sum_open_interest_value']) for r in eligible[t]})!=1]
    selected=[min(eligible[t],key=lambda r:r['received_at_ms']) for t in needed if t in eligible]
    result=dict(base,state='MEASURED' if not missing and not conflicts else 'GAP_OR_CONFLICT',
        latest_point_ms=latest,latest_point_age_ms=cutoff-latest,missing=missing,conflicts=conflicts,selected_receipts=selected,
        points=needed,all_selected_received_before_source=all(r['received_at_ms']<=cutoff for r in selected),
        selected_available_at_hourly_context=sum(r['received_at_ms']<=base['hourly_receipt_cutoff_ms'] and r['period_end_ms']<=base['hourly_receipt_cutoff_ms'] for r in selected)
            if base['hourly_receipt_cutoff_ms'] is not None else None)
    if result['state']=='MEASURED':
        first,last=selected[0],selected[-1]
        result.update(oi_quantity_change_30m=str(D(last['sum_open_interest'])/D(first['sum_open_interest'])-1),
            oi_value_change_30m=str(D(last['sum_open_interest_value'])/D(first['sum_open_interest_value'])-1),
            role='QUANTITY_AND_VALUE_SEPARATE_NOT_DIRECTION_PROOF_OR_THRESHOLD')
    return result


def read_prefixes(root,days,symbols,*,max_total_bytes=512*1024**2,closed_days=False):
    if not 1<=len(days)<=7 or type(max_total_bytes) is not int or not 0<max_total_bytes<=2*1024**3:raise ValueError('reader_scope_bound')
    observations=defaultdict(list);files=[];previous=None;total=rows=retained=0
    for day in days:
        path=root/('date='+day)/'observations.jsonl'
        with path.open('rb') as f:
            f.seek(0,2);size=f.tell()
            if not 0<size<=256*1024**2 or total+size>max_total_bytes:raise ValueError('source_byte_bound')
            f.seek(max(0,size-1000000));tail=f.read(size-f.tell())
            last=tail.rfind(b'\n')
            if last<0:raise ValueError('no_complete_source_row')
            limit=max(0,size-1000000)+last+1
            if (closed_days or day!=days[-1]) and limit!=size:raise ValueError('closed_day_torn_suffix')
            f.seek(0);h=hashlib.sha256();read=0
            while read<limit:
                line=f.readline(min(1000001,limit-read))
                if len(line)>1000000 or not line.endswith(b'\n'):raise ValueError('source_line_bound')
                read+=len(line);h.update(line);r=json.loads(line);claimed=r.pop('record_sha256')
                if hashlib.sha256(canonical(r)).hexdigest()!=claimed:raise ValueError('row_checksum')
                if previous is not None and r['previous_record_sha256']!=previous:raise ValueError('record_chain_gap')
                previous=claimed;rows+=1
                if r.get('schema_version')!='BinanceUsdmOpenInterest5mV1' or r.get('market_environment')!='binance_usdm_public' or r.get('period')!='5m':raise ValueError('foreign_oi')
                if r['period_end_ms']%300000 or not 0<r['requested_at_ms']<=r['received_at_ms']:raise ValueError('oi_clock')
                if not all(D(r[k]).is_finite() and D(r[k])>0 for k in ('sum_open_interest','sum_open_interest_value')):raise ValueError('oi_value')
                if r['symbol'] in symbols:
                    if retained>=600000:raise ValueError('retained_oi_bound')
                    observations[r['symbol']].append(dict(r,record_sha256=claimed))
                    retained+=1
            files.append(dict(path=str(path),observed_size=size,sealed_prefix_bytes=limit,unsealed_suffix_bytes=size-limit,sha256=h.hexdigest()))
            total+=limit
    return observations,dict(files=files,rows=rows,scanned_bytes=total,chain_verified_within_prefixes=True,genesis_verified=False,
        owner_durable_head_available=False,role='CAPTURED_COMPLETE_LINE_PREFIX_NOT_OWNER_COMMIT_HEAD')


def main():
    source=STAGE/'successor_fresh_six_contexts_20261012_v1.json';raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='88683800de9ccb69165f30273b5313c5405dad2325298d72a089900be4c5872e':raise ValueError('six_source_pin')
    cohort=json.loads(raw);symbols={r['symbol'] for r in cohort['rows']}
    obs,proof=read_prefixes(ROOT/'data_lake/market_state/binance_usdm/open_interest_5m',('2026-10-11','2026-10-12'),symbols)
    rows=[measure(r,obs[r['symbol']]) for r in cohort['rows']]
    status_path=ROOT/'research_lab/runtime/liquidation_stabilization_forward_status.json';status_raw=status_path.read_bytes()
    if len(status_raw)>1024**2:raise ValueError('status_bound')
    status=json.loads(status_raw);oi=status['open_interest']
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,proof=proof,source_sha256=hashlib.sha256(raw).hexdigest(),
        status_sha256=hashlib.sha256(status_raw).hexdigest(),status_updated_at=status['updated_at'],liquidation_symbols=status['symbols'],
        oi_scope_mode=oi['scope_mode'],oi_scope_symbol_count=len(oi['symbols']),oi_scope_error=oi['scope_error'],
        feature_wired_to_native=False,economic_validation=False,runtime_authority='NONE',exchange_requests=0,financial_writes=0,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (STAGE/'successor_positioning_availability_20261012_v1.json').open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(captured_at=result['captured_at'],oi_symbols=result['oi_scope_symbol_count'],liquidation_symbols=result['liquidation_symbols'],
        cases=[{k:v for k,v in r.items() if k not in ('selected_receipts','points')} for r in rows],proof=proof)))


if __name__=='__main__':main()
