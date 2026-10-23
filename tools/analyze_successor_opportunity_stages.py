"""Exact candidate -> market job -> join -> durable publication -> attempt trace.

No inference of a lost order merely from an absent attempt or PENDING status.
Publication precedes MARKET_JOB_RESULT by design; that ordering is valid.
"""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
from tools.capture_successor_short_cluster_sources import canonical


def analyze(cohort,stages,paths):
    ids={r['candidate'] for r in cohort['rows']};path_by_id={r['candidate']:r for r in paths['rows']}
    if len(ids)!=len(cohort['rows']) or ids!=set(path_by_id):raise ValueError('whole_candidate_identity')
    queued=defaultdict(list);finished=defaultdict(list);publications=defaultdict(list);draft_rejections=defaultdict(list)
    seen=set()
    for item in stages['rows']:
        e=item['event'];pointer=item['pointer'];claimed=pointer['record_sha256']
        if hashlib.sha256(canonical(e)).hexdigest()!=claimed:raise ValueError('stage_checksum')
        if claimed in seen:raise ValueError('duplicate_stage_record')
        seen.add(claimed);kind=e['kind']
        if kind=='MARKET_JOB_QUEUED':queued[(e['symbol'],e['close_time'])].append(item)
        elif kind=='MARKET_JOB_RESULT':finished[e['result']['job_id']].append(item)
        elif kind=='SIGNAL_PLAN_PUBLICATION':
            for cid in e['plan_ids']:
                if cid in ids:publications[cid].append(item)
        elif kind=='SIGNAL_PLAN_DRAFT_REJECTED':draft_rejections[e.get('join_evidence_id')].append(item)
    rows=[]
    for native in cohort['rows']:
        cid=native['candidate'];side=native['side'];close=native['close_time'];key=(native['symbol'],close)
        jobs=queued[key]
        if len(jobs)>1:raise ValueError('ambiguous_original_market_job')
        job=jobs[0] if jobs else None;results=finished[job['event']['job_id']] if job else []
        if len(results)>1:raise ValueError('ambiguous_market_finish')
        result=results[0]['event']['result'] if results else None
        if result and (result['symbol'],result['close_time'])!=key:raise ValueError('market_result_identity')
        join=(result.get('joins') or {}).get(side) if result else None
        pubs=publications[cid]
        for pub in pubs:
            event=pub['event']
            if event.get('status')!='PUBLISHED' or not close<event['published_at_ms']<close+15000:
                raise ValueError('published_original_deadline')
        first_pub=min((p['event']['published_at_ms'] for p in pubs),default=None)
        previous=path_by_id[cid];selection=previous['selection_stage']
        if selection!='NO_ATTEMPT_LEDGER':attribution=selection
        elif not job:attribution='NO_QUEUED_JOB_IN_PINNED_STAGES'
        elif not result:attribution='NO_FINISHED_JOB_IN_PINNED_STAGES'
        elif result['status']!='CURRENT_MARKET_EVALUATED':attribution='MARKET_JOB_'+result['status']
        elif not join:attribution='SIDE_JOIN_NOT_RETAINED'
        elif join['status']!='ENTRY_MARKET_WINDOW_OBSERVED':attribution='MARKET_JOIN_'+join['status']
        elif first_pub is not None:attribution='PUBLISHED_NO_ATTEMPT'
        elif draft_rejections.get(join.get('evidence_id')):attribution='DRAFT_REJECTED'
        else:attribution='JOIN_READY_PUBLICATION_NOT_PROVED'
        rows.append(dict(candidate=cid,symbol=native['symbol'],side=side,close_time=close,
            previous_selection_stage=selection,attribution=attribution,
            original_job_id=job['event']['job_id'] if job else None,
            job_status=result['status'] if result else None,job_reasons=result.get('reason_codes',[]) if result else [],
            market_read_failures=result.get('market_read_failures',[]) if result else [],
            join_status=join['status'] if join else None,join_reasons=join.get('reason_codes',[]) if join else [],
            join_geometry=join.get('current_geometry') if join else None,join_cost=join.get('cost') if join else None,
            join_evidence_id=join.get('evidence_id') if join else None,
            first_published_at_ms=first_pub,publication_count=len(pubs),
            original_deadline_headroom_ms=close+15000-first_pub if first_pub is not None else None,
            market_finished_at_ms=result.get('completed_at_ms') if result else None,
            source_price_diagnostic=previous['source_price_diagnostic'],
            queue_pointer=job['pointer'] if job else None,result_pointer=results[0]['pointer'] if results else None,
            publication_pointers=[p['pointer'] for p in pubs]))
    groups=defaultdict(list)
    for row in rows:
        for k in ('ALL',row['attribution'],row['side']+':'+row['attribution']):groups[k].append(row)
    summaries={k:dict(count=len(v),public_path_statuses=dict(Counter(r['source_price_diagnostic']['status'] for r in v)),
        reasons=dict(Counter(reason for r in v for reason in (r['join_reasons'] or r['job_reasons']))),
        exchange_codes=dict(Counter(str(e['exchange_code']) for r in v for e in r['market_read_failures'] if e.get('exchange_code') is not None))) for k,v in sorted(groups.items())}
    return dict(rows=rows,groups=summaries,financial_writes=0,exchange_requests=0,runtime_authority='NONE',
        economic_cure=False,guard_loosening_supported=False,unobserved_stage_not_assumed_rejected=True,
        public_price_contacts_not_demo_executable_returns=True)


def main():
    p=argparse.ArgumentParser()
    for k in ('cohort','stages','paths','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();inputs={k:getattr(a,k).read_bytes() for k in ('cohort','stages','paths')}
    out=analyze(*(json.loads(inputs[k]) for k in ('cohort','stages','paths')))
    out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in inputs.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
