"""Independent close-grid arithmetic replay of every original native control."""
import argparse,gzip,hashlib,json
from decimal import Decimal as D
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    for key in ('inventory','cache','result'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    expected={'inventory':'de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c',
              'cache':'897715a82d0d97b436a373f578fae1dcf9cbc44403e0c3e6adb9777afbe02822',
              'result':'86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379'}
    for key,h in expected.items():
        if hashlib.sha256(getattr(a,key).read_bytes()).hexdigest()!=h:raise ValueError('pinned_'+key)
    inv=json.loads(a.inventory.read_bytes());result=json.loads(a.result.read_bytes())
    with gzip.open(a.cache,'rb') as f:cache=json.loads(f.read(128*1024**2+1))
    observations=cache['observations']
    originals={(x['candidate_id'],json.dumps(x['versions'],sort_keys=True)):x for x in inv['patterns'] if x['result'].get('pattern_observed') is True}
    if len(originals)!=2286 or len(result['rows'])!=2286:raise ValueError('original_denominator')
    seen=set()
    def close(symbol,at,cutoff):
        eligible=[D(v['close']) for v in observations.get(symbol,{}).get(str(at),[]) if v['received_at_ms']<=cutoff]
        if not eligible:raise ValueError('MISSING_CAUSAL_RECEIPT:'+str(at))
        if len(set(eligible))!=1:raise ValueError('CONFLICTING_CAUSAL_CLOSE:'+str(at))
        return eligible[0]
    for row in result['rows']:
        key=(row['candidate_id'],json.dumps(row['versions'],sort_keys=True))
        if key in seen or key not in originals:raise ValueError('identity_repeat_or_unknown')
        seen.add(key);source=originals[key];p=source['result'];symbol=source['symbol']
        if row['structural']!=p['status'] or row['side']!=source['side'] or row['symbol']!=symbol or row['close_time']!=source['close_time']:raise ValueError('source_identity_changed')
        original_geometry={k:p.get(k) for k in row['original_geometry']}
        if original_geometry!=row['original_geometry']:raise ValueError('geometry_changed')
        try:
            at=p['signal_close_time'];reference=D(str(p['signal_reference']))
            if at!=source['close_time']:raise ValueError('original_signal_clock_identity')
            actual=close(symbol,at,p['as_of_ms'])
            if abs(reference-actual)>reference*D('1e-12'):raise ValueError('original_reference_mismatch')
            prices=[close(symbol,at+i*300000,2**63-1) for i in range(1,25)]
            expected_path=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',bars=24,end=at+7200000,
                               signed_fraction=str((D(1) if source['side']=='long' else D(-1))*(prices[-1]/reference-1)))
        except (ValueError,KeyError) as exc:expected_path=dict(quality='UNKNOWN',reason=str(exc))
        if expected_path!=row['path']:raise ValueError('independent_path_mismatch:'+row['candidate_id'])
    from tools.analyze_successor_selection_paths import analyze
    obs={s:{int(t):vs for t,vs in clocks.items()} for s,clocks in observations.items()}
    replay=analyze(inv,obs)
    if any(replay[k]!=result[k] for k in ('rows','groups','paired')):raise ValueError('all_payload_replay')
    print(json.dumps(dict(all2286_independent_paths_equal=True,all_rows_groups_cells_equal=True,
                         result_sha256=expected['result'],authority='NONE')))

if __name__=='__main__':main()
