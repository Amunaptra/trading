"""Cold causal ordinal/reset audit. No assumed wave IDs or tuned thresholds."""
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict,Counter
from decimal import Decimal as D
from statistics import median
import json
root=Path('/srv/ai-server/trading')
source=root/'research_lab/reports/successor_natural_loss_evidence_20261009T190445Z.json'
report=json.loads(source.read_text());rows=report['rows'];bars=defaultdict(dict);conflicts=set()
for row in rows:
    for bar in row['causal_pre_bars']+row['closed_post_bars']:
        key=(row['symbol'],bar['close_time'])
        old=bars[row['symbol']].get(bar['close_time'])
        if old and any(D(str(old[k]))!=D(str(bar[k])) for k in ('open','high','low','close')):
            conflicts.add(key)
        bars[row['symbol']][bar['close_time']]=bar
groups=defaultdict(list);features=[]
for row in sorted(rows,key=lambda r:r['opened_at']):
    p=row['pattern'];side=row['side'];sign=1 if side=='long' else -1
    end=p.get('signal_close_time');decision=p.get('decision_time')
    if end is None or decision is None:continue
    base=sorted((b for at,b in bars[row['symbol']].items() if decision-11*300000<=at<=decision),key=lambda b:b['close_time'])
    f=dict(symbol=row['symbol'],side=side,outcome=row['outcome'],net=row['net'],candidate=row['candidate'],
        signal_close=end,decision_time=decision,route=p.get('route'),extension_r=p.get('entry_extension_r'),
        base_complete=len(base)==12 and not any((row['symbol'],b['close_time']) in conflicts for b in base))
    if f['base_complete']:
        closes=[float(base[0]['open'])]+[float(b['close']) for b in base]
        variation=sum(abs(b-a) for a,b in zip(closes,closes[1:]))
        net=closes[-1]-closes[0];high=max(float(b['high']) for b in base);low=min(float(b['low']) for b in base)
        f.update(base_directional_return_pct=100*sign*net/closes[0],
            base_efficiency=abs(net)/variation if variation else 0,
            base_range_pct=100*(high-low)/closes[0])
    prior=groups[(row['symbol'],side)][-1] if groups[(row['symbol'],side)] else None
    f['prior_same_side_in_cohort']=prior['candidate'] if prior else None
    if prior:
        old=prior['pattern'];start=old['signal_close_time'];oldlevel=old['frozen_breakout_level']
        interval=sorted((b for at,b in bars[row['symbol']].items() if start<=at<=end),key=lambda b:b['close_time'])
        expected=(end-start)//300000+1
        complete=len(interval)==expected and not any((row['symbol'],b['close_time']) in conflicts for b in interval)
        f.update(prior_outcome=prior['outcome'],minutes_since_prior=(end-start)/60000,
            prior_frozen_level=oldlevel,new_frozen_level=p['frozen_breakout_level'],
            interval_complete=complete,interval_expected_bars=expected,interval_observed_bars=len(interval),
            old_base_reentered_by_close=(any(sign*(float(b['close'])-oldlevel)<=0 for b in interval) if complete else None),
            context_hour_changed=decision!=old['decision_time'])
    groups[(row['symbol'],side)].append(row);features.append(f)
repeat=[f for f in features if f.get('context_hour_changed') and f.get('interval_complete') and f.get('old_base_reentered_by_close') is False]
first=[f for f in features if not f['prior_same_side_in_cohort']]
stats=[]
for name,subset in [('first_observed_cohort',first),('old_level_survives_hour_change',repeat),('all',features)]:
    stats.append(dict(group=name,count=len(subset),outcomes=dict(Counter(f['outcome'] for f in subset)),
        net=str(sum((D(f['net']) for f in subset),D(0)))))
path=root/'research_lab/reports'/('successor_hourly_reset_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
proof=dict(source=str(source),rows=features,stats=stats,ohlc_conflicts=len(conflicts),exchange_requests=0,financial_writes=0,
    interpretation='SURVIVING_OLD_LEVEL_IS_NOT_PROOF_OF_SAME_IMPULSE_OR_INVALID_REENTRY')
path.write_text(json.dumps(proof,indent=2))
print(json.dumps(dict(report=str(path),stats=stats,repeat_examples=repeat)))
