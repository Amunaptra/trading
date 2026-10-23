"""Complete paired source-denominator comparison, never choose a winning cell."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tools.download_successor_minute_archives import sha, SYMBOLS

BASELINE = 'd25145ab85219d22112710a793ff75623c07fb2f2b1f70fda70bed9d0798c280'
CANDIDATE_FACTS = ('kind','range_identity','at','turns','forming_min_close',
                   'forming_max_close','upper','lower','symbol')


def compare(baseline, revised):
    if sha(baseline/'manifest.json') != BASELINE:
        raise ValueError('original_complete_cohort_pin')
    old, new = [json.loads((p/'manifest.json').read_bytes()) for p in (baseline,revised)]
    if new['observer_model'] != 'SuccessorExteriorBalanceReferenceOwnershipV2-research':
        raise ValueError('declared_revised_source')
    for m in (old,new):
        if (not m['all_symbols_complete'] or m['hourly_rows'] != 87600
                or [r['symbol'] for r in m['results']] != list(SYMBOLS)
                or m['runtime_authority'] != 'NONE' or m['economic_validation']):
            raise ValueError('whole_fixed_scope')
    if old['download_sha256'] != new['download_sha256']:
        raise ValueError('same_archive_scope')
    rows=[]
    for before,after in zip(old['results'],new['results']):
        symbol=before['symbol']; inputs=[]
        for root,pin in ((baseline,before['sha256']),(revised,after['sha256'])):
            path=root/(symbol+'.json')
            if sha(path)!=pin:raise ValueError('complete_symbol_output_hash')
            inputs.append(json.loads(path.read_bytes()))
        a,b=inputs
        def candidate_map(d):
            result={r['range_identity']:{k:r[k] for k in CANDIDATE_FACTS} for r in d['records']}
            if len(result)!=len(d['records']):raise ValueError('duplicate_candidate')
            return result
        if candidate_map(a)!=candidate_map(b):raise ValueError('original_candidate_formation_changed')
        ao={p['observation_id']:p for p in a['observations']}
        bo={p['observation_id']:p for p in b['observations']}
        if len(ao)!=len(a['observations']) or len(bo)!=len(b['observations']):raise ValueError('duplicate_observation')
        common=ao.keys()&bo.keys()
        for identity in common:
            if ao[identity]!=bo[identity] or a['paths'][identity]!=b['paths'][identity]:
                raise ValueError('shared_observation_or_path_changed')
        counts=Counter()
        for record in b['records']:
            for event in record.get('transitions',[]):
                if event['kind']=='EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE':
                    if event['new_first_pivot_at']<=event['escaped_at']:raise ValueError('pre_escape_ancestry')
                    exterior=(event['new_lower']>event['old_upper'] if event['escape_side']=='up' else
                              event['new_upper']<event['old_lower'])
                    if not exterior:raise ValueError('not_strictly_exterior')
                    counts[event['escape_side']]+=1
        rows.append(dict(symbol=symbol,original_candidates=len(a['records']),
            same_candidate_facts=True,original_observations=len(ao),revised_observations=len(bo),
            common_observations=len(common),original_only=len(ao.keys()-bo.keys()),new_only=len(bo.keys()-ao.keys()),
            shared_observations_and_paths_exact=True,exterior_replacements=dict(counts),
            original_groups=a['summary']['groups'],revised_groups=b['summary']['groups']))
    return dict(rows=rows,original_summary=old['summary'],revised_summary=new['summary'],
        original_manifest_sha256=BASELINE,revised_manifest_sha256=sha(revised/'manifest.json'),
        full_candidate_denominator_preserved=True,no_winning_subset_selected=True,
        prior_inspected_dataset=True,unseen_validation=False,economic_cure=False,
        exchange_requests=0,financial_writes=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for n in ('baseline','revised','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();out=compare(a.baseline,a.revised)
    out['implementation_sha256']=sha(Path(__file__))
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
