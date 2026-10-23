"""Summarize already-joined cold evidence; not threshold selection."""
from pathlib import Path
from collections import defaultdict,Counter
from statistics import median
import json,sys
root=Path('/srv/ai-server/trading')
source=Path(sys.argv[1]) if len(sys.argv)>1 else root/'research_lab/reports/successor_natural_loss_evidence_20261009T185616Z.json'
if source.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('report_source_required')
report=json.loads(source.read_text());groups=defaultdict(list)
for r in report['rows']:
    p=r['pattern'];regime=p.get('regime_context') or {}
    groups[(r['outcome'],p.get('route'),regime.get('state'))].append(r)
summary=[]
for key,rows in groups.items():
    extension=[r['pattern']['entry_extension_r'] for r in rows if 'entry_extension_r' in r['pattern']]
    mfe=[r['public_excursions']['public_closed_bar_mfe_r'] for r in rows if r['public_excursions']]
    summary.append(dict(outcome=key[0],route=key[1],regime=key[2],count=len(rows),
        median_extension_r=median(extension) if extension else None,median_public_mfe_r=median(mfe) if mfe else None,
        public_mfe_observed=len(mfe),symbols=[r['symbol'] for r in rows]))
examples=[]
for r in report['rows']:
    if r['symbol'] not in ('USUSDT','KAIAUSDT','STRKUSDT','PHAUSDT','WUSDT'):continue
    p=r['pattern'];regime=p.get('regime_context') or {}
    examples.append(dict(symbol=r['symbol'],side=r['side'],outcome=r['outcome'],opened=r['opened_at'],net=r['net'],
        route=p.get('route'),regime=regime.get('state'),confidence=regime.get('confidence'),
        extension_r=p.get('entry_extension_r'),risk_pct=100*p['risk_distance']/p['signal_reference'] if p.get('signal_reference') else None,
        signal_bar=r['signal_bar'],public_excursions=r['public_excursions']))
print(json.dumps(dict(groups=summary,examples=examples,source=str(source))))
