"""Cold bounded joins of natural closures with retained causal Public evidence.

Public OHLC excursions are not Demo fills or intrabar ordering proof.
"""
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
import json,sys
root=Path('/srv/ai-server/trading')
inventory=root/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json'
data=json.loads(inventory.read_text())
all_natural='--all-natural' in sys.argv
rows=data['rows'] if all_natural else [r for r in data['rows'] if str(r['opened_at']).startswith('2026-10-09')]
symbols={r['symbol'] for r in rows};bars={s:{} for s in symbols};patterns={};joins={}
tokens={b'"symbol":'+json.dumps(s,ensure_ascii=ascii).encode('utf-8') for s in symbols for ascii in (True,False)}
scanned=0;counts=Counter()
lake=root/'data_lake/cpc_successor/entry_v2_coverage'
files=sorted(lake.glob('date=2026-10-0[5-9]/segment=*.jsonl')) if all_natural else sorted((lake/'date=2026-10-09').glob('segment=*.jsonl'))
if len(files)>(128 if all_natural else 32):raise ValueError('segment_count_bound')
for path in files:
    with path.open('rb') as stream:
        for line in stream:
            scanned+=len(line)
            if scanned>(6144 if all_natural else 1024)*1048576:raise ValueError('cold_scan_bound')
            if len(line)>16*1048576:raise ValueError('cold_record_bound')
            if not any(token in line for token in tokens):continue
            try:event=json.loads(line)
            except ValueError:continue
            kind=event.get('kind');receipt=event.get('receipt') or {};symbol=event.get('symbol') or receipt.get('symbol')
            if symbol not in symbols:continue
            counts[kind]+=1
            if kind=='LIVE_CLOSED_RECEIPT':
                at=receipt.get('close_time')
                if at is not None:bars[symbol][at]=receipt
            elif kind=='PATTERN_EVALUATION':patterns[(symbol,event.get('close_time'))]=event
            elif event.get('close_time') is not None and ('joins' in event or 'market' in event):
                joins[(symbol,event['close_time'])]=event
result=[]
for row in rows:
    signal=row.get('signal_plan') or {};end=signal.get('close_time');symbol=row['symbol'];side=row['side']
    pattern=patterns.get((symbol,end),{});p=(pattern.get('results') or {}).get(side,{})
    post_end=int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
    start=min(end-24*300000, int(p.get('decision_time') or end)-12*300000)
    pre=sorted((b for at,b in bars[symbol].items() if start<=at<=end),key=lambda b:b['close_time'])
    post=sorted((b for at,b in bars[symbol].items() if end<at<=post_end),key=lambda b:b['close_time'])
    entry=float(signal['entry_reference']);stop=float(signal['stop_price']);risk=abs(entry-stop);sign=1 if side=='long' else -1
    excursions=None
    if post and risk>0:
        excursions=dict(public_closed_bar_mfe_r=max(sign*(float(b['high' if side=='long' else 'low'])-entry)/risk for b in post),
            public_closed_bar_mae_r=max(-sign*(float(b['low' if side=='long' else 'high'])-entry)/risk for b in post),
            evidence_role='PUBLIC_OHLC_NOT_DEMO_FILL_OR_INTRABAR_ORDERING',closed_post_bars=len(post))
    current=pre[-1] if pre and pre[-1]['close_time']==end else None
    latest_metrics=None
    if current and risk>0:
        high,low,op,cl=map(float,(current['high'],current['low'],current['open'],current['close']))
        latest_metrics=dict(signal_body_pct=100*abs(cl-op)/op,signal_range_r=(high-low)/risk,
            close_location=(cl-low)/(high-low) if high>low else None,
            directional_body_r=sign*(cl-op)/risk)
    result.append(dict(symbol=symbol,side=side,outcome=row['outcome'],net=row['net_pnl_usdt'],candidate=row['successor_candidate_id'],
        signal_close=end,pattern_present=bool(pattern),pattern=p,join=joins.get((symbol,end)),
        signal_bar=latest_metrics,public_excursions=excursions,public_pre_bars=len(pre),
        opened_at=row['opened_at'],closed_at=row['closed_at'],geometry=row['plan_geometry'],
        causal_pre_bars=pre,closed_post_bars=post))
artifact=root/'research_lab/reports'/('successor_natural_loss_evidence_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
report=dict(inventory=str(inventory),rows=result,bytes_scanned=scanned,files=len(files),kinds=dict(counts),
    exchange_requests=0,financial_writes=0,scope='ALL100_NATURAL_CAUSAL_EVIDENCE' if all_natural else '2026-10-09_NATURAL_CLOSED_PUBLIC_CAUSAL_EVIDENCE')
artifact.write_text(json.dumps(report,indent=2))
print(json.dumps(dict(report=str(artifact),natural_today=len(result),bytes_scanned=scanned,
    rows=[{k:r[k] for k in ('symbol','side','outcome','pattern_present','signal_bar','public_excursions')} for r in result[:3]],
    stop_pattern_example=next((r['pattern'] for r in result if r['outcome']=='stop' and r['pattern_present']),None))))
