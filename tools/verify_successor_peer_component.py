"""Independent cold replay from bounded observation artifact; never archive IO."""
import argparse,gzip,hashlib,json
from collections import Counter
from pathlib import Path
from tools.analyze_successor_market_component import SOURCES
from tools.analyze_successor_peer_component import measure,summarize
from tools.compare_successor_market_components import compare

def main():
    p=argparse.ArgumentParser();p.add_argument('--reports',type=Path,required=True);a=p.parse_args();root=a.reports
    report=root/'successor_peer_component_20261011_v1.json';cache=root/'successor_peer_component_observations_20261011_v1.json.gz'
    if hashlib.sha256(report.read_bytes()).hexdigest()!='89c3dc207f864a6e287e05d3855341acecc3b22bca8e791a76168786f12a1e59':raise ValueError('result_bytes_mismatch')
    if cache.stat().st_size>10*1024**2:raise ValueError('compressed_cache_bound')
    r=json.loads(report.read_bytes());digest=hashlib.sha256(cache.read_bytes()).hexdigest()
    if digest!=r['observations_sha256']:raise ValueError('cache_bytes_mismatch')
    with gzip.open(cache,'rb') as f:raw=f.read(128*1024**2+1)
    if len(raw)>128*1024**2:raise ValueError('decoded_cache_bound')
    data=json.loads(raw);del raw
    if data['proof']!=r['proof'] or data['source_hashes']!=r['source_hashes']:raise ValueError('cache_lineage_mismatch')
    obs={s:{int(t):vs for t,vs in clocks.items()} for s,clocks in data['observations'].items()}
    output=[]
    for n,(count,h) in SOURCES.items():
        raw=(root/n).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('source_hash:'+n)
        rows=json.loads(raw)['rows']
        if len(rows)!=count:raise ValueError('source_count')
        for row in rows:
            try:output.append(measure(row,obs))
            except ValueError as exc:output.append({k:row[k] for k in ('candidate','symbol','side','outcome','net')}|dict(quality='UNKNOWN',reason=str(exc)))
    if output!=r['rows'] or summarize(output)!=r['groups']:raise ValueError('full_170_replay_mismatch')
    btc_raw=(root/'successor_market_component_20261011_v1.json').read_bytes();btc=json.loads(btc_raw)
    paired=json.loads((root/'successor_peer_btc_paired_20261011_v1.json').read_bytes())
    if hashlib.sha256(btc_raw).hexdigest()!=paired['btc_sha256'] or hashlib.sha256(report.read_bytes()).hexdigest()!=paired['peer_sha256']:raise ValueError('paired_hash_mismatch')
    if compare(btc,r)!=paired['groups']:raise ValueError('paired_group_mismatch')
    print(json.dumps(dict(all170_rows_replayed=True,groups_equal=True,paired_groups_equal=True,
                         quality=dict(Counter(x['quality'] for x in output)),cache_sha256=digest)))

if __name__=='__main__':main()
