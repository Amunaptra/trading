"""All170 frozen closures: risk-independent context, no outcome-conditioned rule."""
import argparse,hashlib,json
from collections import Counter
from pathlib import Path
from tools.analyze_successor_market_component import SOURCES
from research_lab.cpc_successor_v1.entry_context_evidence_v3 import build_context

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    rows=[];seen=set()
    for name,(count,sha) in SOURCES.items():
        raw=(a.source_dir/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('pinned_source_checksum:'+name)
        source=json.loads(raw)
        if len(source['rows'])!=count:raise ValueError('source_count')
        for r in source['rows']:
            cid=r['candidate']
            if cid in seen:raise ValueError('duplicate_candidate')
            seen.add(cid)
            # Closure metadata is attached only after causal context measurement.
            context=build_context(symbol=r['symbol'],side=r['side'],pattern=r['pattern'],
                causal_bars=r['causal_pre_bars'],conflicting_close_times=r['conflicting_close_times'])
            rows.append(dict(candidate=cid,symbol=r['symbol'],side=r['side'],context=context,
                             original_outcome=r['outcome'],original_net=r['net']))
    if len(rows)!=170:raise ValueError('all170_required')
    groups=Counter((r['side'],r['context']['quality'],r['context'].get('phase','UNKNOWN')) for r in rows)
    result=dict(schema='SuccessorIndependentEntryContextReplayV3',runtime_authority='NONE',economic_cure='OPEN',
                threshold_search=False,financial_writes=0,sources=SOURCES,rows=rows,
                groups=[dict(side=k[0],quality=k[1],phase=k[2],count=v) for k,v in sorted(groups.items())])
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(terminal=True,groups=result['groups'],displacement_quality=dict(Counter(
        r['context'].get('displacement',{}).get('quality','PREFIX_UNAVAILABLE') for r in rows)))))

if __name__=='__main__':main()
