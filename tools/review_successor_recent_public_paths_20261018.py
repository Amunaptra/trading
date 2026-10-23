"""Cold forward-price evidence for ten already-source-replayed recent closes.

No API or hypothesis/threshold search. Outcomes and input groups fixed before
forward-path reads. Old already-reconstructed 8+5 owners are not re-read.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

BASE=Path('data_lake/research/successor_post_clock_delta_20261018_v1')
PACK=Path('data_lake/research/successor_recent_public_paths_20261018_v1')
GROUPS=(('oct17_two','heartbeat_delta_2026-10-17.json','heartbeat_sources_2026-10-17.json',2),
        ('oct18_five','heartbeat_delta_2026-10-18.json','heartbeat_sources_2026-10-18.json',5),
        ('oct18_two','heartbeat_delta_20261018T0343.json','heartbeat_sources_20261018T0343_v1.json',2),
        ('oct18_one','heartbeat_delta_20261018T0650.json','heartbeat_sources_20261018T0650_v1.json',1))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',action='store_true')
    parser.add_argument('--analyze',action='store_true')
    args=parser.parse_args()
    if args.capture:
        stage=Path('/tmp/successor_recent_public_paths_20261018')
        sys.path.insert(0,str(stage))
        import capture_successor_post_clock_public_paths_20261017 as capture
        manifest=json.loads((stage/'manifest.json').read_bytes())
        for group in manifest['groups']:
            directory=stage/group['name']
            completed=directory/'public_paths_v1.json'
            if completed.exists():
                prior=json.loads(completed.read_bytes())
                if prior['input_sha256']!=group['capture_sha256'] or len(prior['owners'])!=group['count']:
                    raise ValueError('completed_group_drift')
                print(json.dumps(dict(group=group['name'],resume='PRESERVED_EXISTING_COMPLETE_GROUP')),flush=True)
                continue
            capture.main(capture_path=directory/'capture.json',input_pin=group['capture_sha256'],
                         stage=directory,archive_day=group['exit_day'])
        return
    if args.analyze:
        from tools.analyze_successor_post_clock_public_paths_20261017 import analyze
        manifest=json.loads((PACK/'manifest.json').read_bytes())
        results=[]
        for group in manifest['groups']:
            directory=PACK/group['name']
            capture_raw=(directory/'capture.json').read_bytes()
            sources_raw=(directory/'sources.json').read_bytes()
            if hashlib.sha256(capture_raw).hexdigest()!=group['capture_sha256'] or hashlib.sha256(sources_raw).hexdigest()!=group['sources_sha256']:
                raise ValueError('sealed_group_drift')
            path_raw=(directory/'public_paths_v1.json').read_bytes()
            result=analyze(json.loads(capture_raw),json.loads(sources_raw),json.loads(path_raw),
                           expected_count=group['count'],input_pin=group['capture_sha256'])
            result['name']=group['name'];result['paths_sha256']=hashlib.sha256(path_raw).hexdigest()
            results.append(result)
        output=dict(groups=results,all10retained=True,outcome_selection=False,
                    scope='TEN_RECENT_CLOSES_WITH_ALREADY_REPLAYED_ORIGINAL_SOURCES_NOT_ALL_CURRENT_SOURCE_CLOSES',
                    exchange_requests=0,runtime_changes=0,financial_writes=0,economic_cure_established=False)
        with (PACK/'analysis_v1.json').open('x') as stream:json.dump(output,stream,sort_keys=True,indent=2)
        for result in results:print(json.dumps(dict(name=result['name'],groups=result['groups'])))
        return
    PACK.mkdir(exist_ok=False)
    manifest=dict(groups=[],exchange_requests=0,runtime_changes=0,financial_writes=0,
                  scope='TEN_RECENT_SOURCE_REPLAYED_CLOSES',selected_before_public_forward_path_read=True)
    candidates=set()
    for name,capture_name,source_name,count in GROUPS:
        capture_raw=(BASE/capture_name).read_bytes();source_raw=(BASE/source_name).read_bytes()
        capture=json.loads(capture_raw);sources=json.loads(source_raw)
        if len(capture['owners'])!=count or len(sources['owners'])!=count:raise ValueError('fixed_group_size')
        days=set()
        for row in capture['owners']:
            if row['candidate'] in candidates:raise ValueError('duplicate_owner')
            candidates.add(row['candidate'])
            exit_ms=max(o['time'] for o in row['owner']['exit_orders'])
            close=((exit_ms+1+299999)//300000)*300000-1
            days.add(datetime.fromtimestamp(close/1000,timezone.utc).date().isoformat())
        if len(days)!=1:raise ValueError('single_exit_day_required')
        directory=PACK/name;directory.mkdir()
        for filename,raw in [('capture.json',capture_raw),('sources.json',source_raw)]:
            with (directory/filename).open('xb') as stream:stream.write(raw)
        manifest['groups'].append(dict(name=name,count=count,exit_day=days.pop(),
            capture_sha256=hashlib.sha256(capture_raw).hexdigest(),sources_sha256=hashlib.sha256(source_raw).hexdigest()))
    if len(candidates)!=10:raise ValueError('ten_distinct_required')
    with (PACK/'manifest.json').open('x') as stream:json.dump(manifest,stream,sort_keys=True,indent=2)
    print(json.dumps(manifest))


if __name__=='__main__':main()
