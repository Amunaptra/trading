"""Cold causal volume comparison. No fitted thresholds or execution authority."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from statistics import median
from tools.analyze_successor_native_source_shape import measure as price_measure
from research_lab.cpc_successor_v1.bar_volume_v3 import receipt_volume

FIELDS = ('signal_over_base_median', 'signal_over_base_mean',
          'last_three_over_first_three_mean')
CUTOVER = 1791591464923


def measure(row):
    price_measure(row, 12)  # exact causal prices, native level and source prefix
    p = row['pattern']
    bars = sorted(row['causal_pre_bars'], key=lambda b: b['close_time'])
    base = [b for b in bars if b['close_time'] <= p['decision_time']][-12:]
    window = base + [bars[-1]]
    observed = [receipt_volume(b, as_of_ms=p['as_of_ms']) for b in window]
    invalid = [v['volume_quality'] for v in observed
               if v['volume_quality'] not in ('OK', 'NO_RECORDED_TRADES')]
    common = dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
                  cohort=row.get('cohort'), route=p['route'], outcome=row['outcome'],
                  after_retention_cutover=p['as_of_ms'] >= CUTOVER)
    if invalid:
        return dict(**common, quality='UNKNOWN', reasons=dict(Counter(invalid)), features=None)
    values = [D(str(v['volume'])) for v in observed]
    med = median(values[:12]); mean = sum(values[:12]) / 12
    first = sum(values[:3]) / 3; last = sum(values[9:12]) / 3
    return dict(**common, quality='MEASURED', reasons={}, features=dict(
        signal_over_base_median=str(values[-1] / med) if med else None,
        signal_over_base_mean=str(values[-1] / mean) if mean else None,
        last_three_over_first_three_mean=str(last / first) if first else None))


def analyze(sources):
    rows=[]; seen=set()
    for index, source in enumerate(sources, 1):
        for row in source['rows']:
            if row['candidate'] in seen: raise ValueError('duplicate_candidate')
            seen.add(row['candidate'])
            try: result=measure(row)
            except (ValueError, KeyError, TypeError) as exc:
                result=dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
                            cohort=row.get('cohort'), outcome=row['outcome'],
                            route=row.get('pattern', {}).get('route'), quality='UNKNOWN',
                            reasons={'price_prefix:'+str(exc):1}, features=None)
            result['source_dataset']=index; rows.append(result)
    groups=[]
    for key in sorted({(r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route'],r['outcome']) for r in rows}):
        chosen=[r for r in rows if (r['source_dataset'],r['cohort'] or 'source_cohort',r['side'],r['route'],r['outcome'])==key]
        features={}
        for f in FIELDS:
            v=[D(r['features'][f]) for r in chosen if r['features'] and r['features'][f] is not None]
            features[f]=dict(n=len(v),median=str(median(v)) if v else None)
        groups.append(dict(source_dataset=key[0],cohort=key[1],side=key[2],route=key[3],outcome=key[4],
                           n=len(chosen),quality=dict(Counter(r['quality'] for r in chosen)),features=features))
    return dict(denominator=len(rows),quality=dict(Counter(r['quality'] for r in rows)),rows=rows,groups=groups,
                volume_unit='BASE_ASSET',not_aggressor_flow=True,threshold_search=False,
                selection_bias='Only complete retained windows; not representative of all trades',
                economic_validation=False,runtime_authority='NONE',execution_authority='NONE',exchange_requests=0)


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--sources',type=Path,nargs='+',required=True)
    parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
    expected=['18a0a76aeafd3695041ee2f1a6f8031dfb78b042801fe0005eb286913aa61bfc',
              '353c76d7bda21f5e80126c2dfd43875a3dc169027ec170381b6a090d7de8d86c',
              'e382e1b7a632e70ccc220f52baad01f3f7dfbde56911a9a9d70e5a7e6b9850bb']
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if [sha(p) for p in args.sources]!=expected: raise ValueError('frozen_sources_required')
    result=analyze([json.loads(p.read_bytes()) for p in args.sources])
    result['source_hashes']=expected
    result['runner_hash']=sha(Path(__file__))
    with args.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__': main()
