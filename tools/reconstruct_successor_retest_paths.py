"""Causal closed-bar route anatomy from previously extracted evidence only."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone
root=Path('/srv/ai-server/trading')
source=Path(sys.argv[1]) if len(sys.argv)>1 else root/'research_lab/reports/successor_natural_loss_evidence_20261009T185955Z.json'
if source.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('report_source_required')
report=json.loads(source.read_text());results=[]
for row in report['rows']:
    p=row['pattern']
    if p.get('route')!='CLOSED_5M_RETEST_RECLAIM':continue
    sign=1 if row['side']=='long' else -1;decision=p['decision_time'];level=p['frozen_breakout_level']
    first=p['first_breakout_close_time'];signal=p['signal_close_time'];risk=p['risk_distance']
    bars=row['causal_pre_bars'];base=[b for b in bars if b['close_time']<=decision][-12:]
    post=[b for b in bars if decision<b['close_time']<=signal]
    if not post or not base:continue
    path=[]
    for b in post:
        high,low,op,cl=map(float,(b['high'],b['low'],b['open'],b['close']))
        path.append(dict(close_time=b['close_time'],open=op,high=high,low=low,close=cl,
            directional_distance_to_level_r=sign*(cl-level)/risk,
            touch_level=low<=level if sign>0 else high>=level,
            direction_body=sign*(cl-op)>0))
    last=path[-1];prior=path[-2] if len(path)>1 else None
    after=[b for b in path if first<b['close_time']<signal]
    prior_break=next((b for b in path if b['close_time']==first),None)
    preceding=([prior_break] if prior_break else [])+after
    corrective=[b for before,b in zip(preceding,preceding[1:])
                if sign*(b['close']-before['close'])<0]
    basefirst=float(base[0]['open']);baselast=float(base[-1]['close'])
    item=dict(symbol=row['symbol'],side=row['side'],outcome=row['outcome'],net=row['net'],
        candidate=row['candidate'],base_bars=len(base),base_directional_return_pct=100*sign*(baselast/basefirst-1),
        time_since_first_breakout_minutes=(signal-first)/60000,
        separate_corrective_close_observed=bool(corrective),
        pullback_close_bars=len(corrective),closed_bar_ordering_cannot_prove_intrabar_retest=True,
        retest_contacts_after_first=sum(b['touch_level'] for b in path if b['close_time']>first),
        resume_new_extreme_close=(sign*(last['close']-(prior['low'] if sign<0 else prior['high']))>0) if prior else None,
        signal_directional_close_change_r=sign*(last['close']-prior['close'])/risk if prior else None,
        frozen_level=level,stop=p['stop_price'],risk_pct=100*risk/p['signal_reference'],path=path)
    results.append(item)
artifact=root/'research_lab/reports'/('successor_retest_path_anatomy_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
artifact.write_text(json.dumps(dict(source=str(source),rows=results,financial_writes=0,exchange_gets=0),indent=2))
print(json.dumps(dict(report=str(artifact),rows=results)))
