"""Locate original sources of the frozen 43 closures, all outcomes included.

Endpoint clock selection is only a positive-record locator, NOT absence proof.
Historical spans are read once; exact pointers are retained for further work.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,endpoints,canonical,sha,MAX_ROW,FIVE
from tools.capture_successor_eleven_sources import validate


def targets(reviews,snapshot):
    wanted={};seen=set();cash={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    for review in reviews:
        if len(review['rows'])!=review['actual_new_count']:raise ValueError('review_count')
        for row in review['rows']:
            cid=row['candidate']
            if cid in seen:raise ValueError('duplicate_candidate')
            seen.add(cid);c=cash[cid]
            if any(str(c[k])!=str(row[j]) for k,j in [('symbol','symbol'),('side','side'),('outcome','outcome'),('net_pnl_usdt','net')]):
                raise ValueError('canonical_review_identity')
            signal=snapshot['new_owners'][cid]['intent']['successor_signal_plan']
            key=(c['symbol'],signal['close_time'],signal['source_evidence_id'])
            if key in wanted:raise ValueError('duplicate_source')
            wanted[key]=dict(cash=c,signal=signal)
    return wanted


def positive_locator_ranges(header, clocks, radius=4*1024**2):
    """Time interpolation only locates positive records; NEVER proves absence.

    No timestamp monotonicity assumption is promoted into an absence claim.
    Ranges are merged before reads; old full-span modes are unaffected.
    """
    size=header['committed_bytes'];first=header['first_recorded_ms'];last=header['last_recorded_ms']
    ranges=[]
    for time in clocks:
        fraction=(time-first)/(last-first) if last>first else .5
        center=int(size*min(1,max(0,fraction)))
        start,end=max(0,center-radius),min(size,center+radius)
        if start<end:ranges.append((start,end))
    merged=[]
    for start,end in sorted(ranges):
        if merged and start<=merged[-1][1]:merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
        else:merged.append((start,end))
    return merged


def read_positive_ranges(selected,wanted):
    needle=re.compile(b'|'.join(re.escape(k[2].encode()) for k in wanted));found={};scans=[];budget=0
    planned=[]
    for h in selected:
        clocks=[k[1] for k in wanted if min(h['first_recorded_ms'],h['last_recorded_ms'])-FIVE<=k[1]
                <=max(h['first_recorded_ms'],h['last_recorded_ms'])+FIVE]
        for start,end in positive_locator_ranges(h,clocks):
            # A leading fragment is discarded; a trailing line may extend MAX_ROW.
            planned.append((h,start,end));budget+=end-start+MAX_ROW
    if not planned or budget>2*1024**3:raise ValueError('bounded_positive_locator_budget')
    for h,start,end in planned:
        digest=__import__('hashlib').sha256();count=0
        with Path(h['path']).open('rb') as stream:
            stream.seek(start)
            if start:stream.readline(MAX_ROW+1)
            begin=stream.tell()
            while stream.tell()<end:
                offset=stream.tell();line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-offset))
                if not line:break
                count+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('positive_locator_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or not needle.search(line):continue
                event,claimed=record(line);key=(event['symbol'],event['close_time'],event['aggressor_flow_evidence']['price_evidence_id'])
                if key not in wanted:continue
                pointer=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)
                if key in found:
                    if found[key]['pointer']!=pointer:raise ValueError('duplicate_original_event')
                    continue
                found[key]=validate(event,claimed,pointer,wanted[key])
        scans.append(dict(path=h['path'],range_start=begin,range_bytes=count,range_sha256=digest.hexdigest(),
                          complete_segment_scanned=False))
        print(json.dumps(dict(segment=h['path'],range_start=begin,matched=len(found),expected=len(wanted))),flush=True)
    return found,scans,sum(s['range_bytes'] for s in scans)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--matched-followup',action='store_true',help='Frozen complete 16-closure follow-up, all outcomes')
    p.add_argument('--cost-followup',action='store_true',help='Frozen complete 63-closure cost follow-up, all outcomes')
    p.add_argument('--resume-positive',type=Path,help='Revalidate positive pointers; full-scan only unresolved source segments')
    args=p.parse_args()
    if args.matched_followup and args.cost_followup:raise ValueError('single_frozen_population_required')
    if args.resume_positive and not args.cost_followup:raise ValueError('resume_only_frozen_cost_followup')
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    names=['successor_latest_cash_execution_20261014_local_v1.json',
           'successor_overnight_cash_execution_20261014_local_v1.json',
           'successor_current_loss_delta_20261014_post_fee_v1.json']
    expected=43
    if args.cost_followup:
        names=['successor_current_cash_execution_20261016_v1.json',
               'successor_current_loss_delta_20261016_v1.json']
        pins=['16e5ee63970dd4d7ca627cd6a4a04ec95b2167061a66c03a57ce64db81bd61ff',
              'c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557']
        raw=[(STAGE/n).read_bytes() for n in names]
        if list(map(sha,raw))!=pins:raise ValueError('frozen_cost_followup_inputs')
        wanted=targets([json.loads(raw[0])],json.loads(raw[1]));expected=63
    elif args.matched_followup:
        names=['successor_matched_followup_cash_20261015_v1.json',
               'successor_current_loss_delta_20261015_matched_followup_v1.json']
        pins=['40f460088c4684e817f8efa40e11427369d2f34b8e01602c8bb54949b4bc5cdf',
              'ea5092fdf42ebb02c188f93bba1778ef36b85a097f395d2a6ac2bdb84f8c3064']
        raw=[(STAGE/n).read_bytes() for n in names]
        if list(map(sha,raw))!=pins:raise ValueError('frozen_followup_inputs')
        wanted=targets([json.loads(raw[0])],json.loads(raw[1]));expected=16
    else:
        raw=[(STAGE/n).read_bytes() for n in names]
        joint=json.loads((STAGE/'successor_joint_cash_contract_20261014_v1.json').read_bytes())
        for n,b in zip(names[:2],raw):
            if sha(b)!=joint['inputs'][n]:raise ValueError('frozen_cash_input')
        if sha(raw[2])!='36b87d7c9eac1533f69c08df11cb72ce8cb50f033949af2ceccf55dda1f73726':raise ValueError('snapshot_pin')
        wanted=targets([json.loads(b) for b in raw[:2]],json.loads(raw[2]))
    if len(wanted)!=expected:raise ValueError('complete_frozen_closures_required')
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
    if sha(canonical(head))!=envelope['head_sha256']:raise ValueError('head_checksum')
    days={datetime.fromtimestamp(k[1]/1000,timezone.utc).date().isoformat() for k in wanted}
    selected=[]
    for day in sorted(days):
        if day>head['day']:raise ValueError('uncommitted_day')
        clocks=[k[1] for k in wanted if datetime.fromtimestamp(k[1]/1000,timezone.utc).date().isoformat()==day]
        paths=sorted((lake/('date='+day)).glob('segment=*.jsonl'))
        if not 0<len(paths)<=128:raise ValueError('day_segment_bound')
        headers=[]
        for path in paths:
            number=int(path.stem.split('=')[1])
            if day==head['day'] and number>head['segment']:continue
            limit=head['segment_bytes'] if day==head['day'] and number==head['segment'] else path.stat().st_size
            headers.append(endpoints(path,limit))
        choices=[i for i,h in enumerate(headers) if any(min(h['first_recorded_ms'],h['last_recorded_ms'])<=t+FIVE
            and max(h['first_recorded_ms'],h['last_recorded_ms'])>=t for t in clocks)]
        selected.extend(headers[j] for j in sorted({j for i in choices for j in (i-1,i,i+1) if 0<=j<len(headers)}))
    prior_hash=None;found={};scans=[];unresolved=wanted
    if args.resume_positive:
        priorraw=args.resume_positive.read_bytes();prior=json.loads(priorraw);prior_hash=sha(priorraw)
        if prior['inputs']!={n:sha(b) for n,b in zip(names,raw)} or prior['expected']!=expected:raise ValueError('resume_parent_identity')
        for row in prior['rows']:
            pointer=row['pointer']
            with Path(pointer['path']).open('rb') as stream:
                stream.seek(pointer['offset']);line=stream.read(pointer['bytes'])
            event,claimed=record(line);key=(event['symbol'],event['close_time'],event['aggressor_flow_evidence']['price_evidence_id'])
            if claimed!=pointer['record_sha256'] or key in found:raise ValueError('resume_pointer_identity')
            found[key]=validate(event,claimed,pointer,wanted[key])
            if found[key]!=row:raise ValueError('resume_record_changed')
        unresolved={k:v for k,v in wanted.items() if k not in found}
        selected=[h for h in selected if any(min(h['first_recorded_ms'],h['last_recorded_ms'])<=k[1]+FIVE
                  and max(h['first_recorded_ms'],h['last_recorded_ms'])>=k[1] for k in unresolved)]
    budget=sum(h['committed_bytes'] for h in selected)
    partial=args.cost_followup and not args.resume_positive
    if not selected or (not partial and budget>2*1024**3):raise ValueError('cold_read_budget')
    needle=re.compile(b'|'.join(re.escape(k[2].encode()) for k in unresolved))
    if partial:found,scans,budget=read_positive_ranges(selected,wanted)
    for h in ([] if partial else selected):
        pos=0;digest=__import__('hashlib').sha256()
        with Path(h['path']).open('rb') as stream:
            while pos<h['committed_bytes']:
                offset=pos;line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('committed_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or not needle.search(line):continue
                event,claimed=record(line);key=(event['symbol'],event['close_time'],event['aggressor_flow_evidence']['price_evidence_id'])
                if key not in unresolved:continue
                if key in found:raise ValueError('duplicate_original_event')
                pointer=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)
                found[key]=validate(event,claimed,pointer,wanted[key])
        scans.append(dict(h,scanned_sha256=digest.hexdigest()))
        print(json.dumps(dict(segment=h['path'],matched=len(found),expected=expected)),flush=True)
    missing=[dict(symbol=k[0],close_time=k[1],source_evidence_id=k[2]) for k in wanted if k not in found]
    out=dict(expected=expected,matched=len(found),missing=missing,rows=sorted(found.values(),key=lambda r:r['cash']['opened_at']),
        inputs={n:sha(b) for n,b in zip(names,raw)},scans=scans,scanned_bytes=budget,captured_head=envelope,
        all_closure_outcomes_included=True,full_birth_cohort_included=False,absence_inferred=False,
        endpoint_monotonicity_proved=False,full_chain_verified=False,exchange_requests=0,financial_writes=0,
        runtime_authority='NONE',economic_validation=False)
    out['positive_locator_parent_sha256']=prior_hash
    out['locator_mode']='TIME_INTERPOLATION_POSITIVE_ONLY' if partial else 'FULL_SELECTED_SEGMENTS_WITH_REVALIDATED_POSITIVE_POINTERS' if prior_hash else 'FULL_SELECTED_SEGMENTS'
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(dict(matched=len(found),missing=missing,scanned_bytes=budget)))
    if missing:raise SystemExit(2)


if __name__=='__main__':main()
