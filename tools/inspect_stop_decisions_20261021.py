"""Read original sources for the frozen complete 21-closure cohort; no APIs."""
import hashlib,importlib.util,json,sys
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/stop_cause_20261021_v1')
sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
def main():
    STAGE.mkdir(exist_ok=True)
    capture=Path('/tmp/successor_post_clock_epoch_20261017/review_20261020T1546_v1.json')
    original=json.loads(capture.read_text())
    rows=[r for r in original['owners'] if r['state']=='CLOSED']
    assert len(rows)==21
    selected=dict(original,owners=rows)
    raw=json.dumps(selected,sort_keys=True,indent=2).encode();pin=hashlib.sha256(raw).hexdigest()
    path=STAGE/'closed_cohort.json'
    if path.exists():assert path.read_bytes()==raw
    else:path.write_bytes(raw)
    def module(name,file):
        spec=importlib.util.spec_from_file_location(name,STAGE/file);m=importlib.util.module_from_spec(spec)
        sys.modules[name]=m;spec.loader.exec_module(m);return m
    m=module('capture_frozen_sources','capture_successor_post_clock_sources_20261017.py')
    sources=STAGE/'original_sources_v1.json'
    if not sources.exists():
        # Resume exact successful checkpoints; merge unresolved clock ranges so
        # sibling symbols at the same close do not reread the same large span.
        from datetime import datetime,timezone
        lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
        envelope=json.loads((lake/'durable_head.json').read_text());head=envelope['head']
        assert m.sha(m.canonical(head))==envelope['head_sha256']
        headers=[]
        for p in sorted((lake/'date=2026-10-20').glob('segment=*.jsonl')):
            limit=head['segment_bytes'] if head['day']=='2026-10-20' and int(p.stem.split('=')[1])==head['segment'] else p.stat().st_size
            headers.append(m.endpoints(p,limit))
        assert 0<len(headers)<=128
        found={};wanted={};ranges={}
        for row in rows:
            plan=row['owner']['signal_plan'];cid=plan['candidate_id'];cache=STAGE/('source_'+cid+'.json')
            if cache.exists():found[cid]=json.loads(cache.read_text());continue
            wanted[plan['source_evidence_id']]=(row,plan)
            t=plan['close_time']
            choices=[i for i,h in enumerate(headers) if min(h['first_recorded_ms'],h['last_recorded_ms'])<=t+300000 and max(h['first_recorded_ms'],h['last_recorded_ms'])>=t]
            for j in sorted({j for i in choices for j in (i-1,i,i+1) if 0<=j<len(headers)}):
                interval,_=m.adaptive_positive_range(headers[j],t)
                ranges.setdefault(j,[]).append(interval)
        merged=[]
        for j,spans in ranges.items():
            group=[]
            for left,right in sorted(spans):
                if group and left<=group[-1][1]:group[-1]=(group[-1][0],max(right,group[-1][1]))
                else:group.append((left,right))
            merged.extend((j,left,right) for left,right in group)
        assert sum(end-start for _,start,end in merged)<=256*1024**2,'merged_read_budget'
        total=0
        needles=[s.encode() for s in wanted]
        for j,start,end in merged:
            h=headers[j]
            with Path(h['path']).open('rb') as stream:
                stream.seek(start)
                if start:stream.readline(m.MAX_ROW+1)
                while stream.tell()<end:
                    offset=stream.tell();line=stream.readline(min(m.MAX_ROW+1,h['committed_bytes']-offset))
                    if not line:break
                    total+=len(line);assert total<=256*1024**2+m.MAX_ROW
                    if b'"kind":"PATTERN_EVALUATION"' not in line or not any(n in line for n in needles):continue
                    event,claimed=m.record(line);identity=event['aggressor_flow_evidence']['price_evidence_id']
                    if identity not in wanted:continue
                    row,plan=wanted[identity];cid=plan['candidate_id']
                    assert event['symbol']==plan['symbol'] and event['close_time']==plan['close_time']
                    assert event['membership_sha256']==plan['membership_sha256'] and event['entry_policy_sha256']==plan['entry_policy_sha256']
                    m.replay_work_archive(event['aggressor_flow_evidence'])
                    record=dict(candidate=cid,canonical=row['canonical'],source=dict(event=event,pointer=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)))
                    if cid in found:assert found[cid]==record
                    else:
                        found[cid]=record;(STAGE/('source_'+cid+'.json')).write_text(json.dumps(record,indent=2,sort_keys=True))
            print(json.dumps(dict(merged_bytes=total,matched=len(found),expected=21)),flush=True)
        assert len(found)==21,'unresolved_sources_retained_no_absence_inference'
        sources.write_text(json.dumps(dict(input_sha256=pin,owners=[found[r['candidate']] for r in rows],
            captured_head=envelope,resume_scanned_bytes=total,absence_inferred=False,exchange_requests=0),indent=2,sort_keys=True))
    import tools
    tools.__path__.insert(0,str(STAGE))
    a=module('analyze_frozen_sources','analyze_successor_post_clock_sources_20261017.py')
    result=a.analyze(selected,json.loads(sources.read_text()),expected_count=21,input_pin=pin)
    output=STAGE/'decision_analysis.json'
    if output.exists():raise ValueError('immutable_analysis_output')
    output.write_text(json.dumps(result,indent=2,sort_keys=True))
    print(json.dumps(result))
if __name__=='__main__':main()
