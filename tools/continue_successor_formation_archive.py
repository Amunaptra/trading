"""Cold continuation from verified committed receipts, not cache re-bootstrap.

Produces bounded research bundles (explicitly NOT native runtime checkpoints).
Every bundle retains <=48 source bars, new clocks <=12, linked to archive SHA.
48 is the existing feature module's input bound, not a trading admission gate.
"""
import argparse
import copy
import json
from pathlib import Path
from tools.continue_successor_formation_cohort import module,summary
from tools.analyze_successor_unselected_formation import load_source
from tools.extract_successor_formation_archive import canonical,digest,FIVE


def validate_archive(archive,cohort,seed_sha):
    body={k:v for k,v in archive.items() if k not in ('archive_sha256','seed_file_sha256')}
    if digest(canonical(body))!=archive['archive_sha256']:raise ValueError('archive_checksum')
    if (archive['schema_version']!='SuccessorFormationCommittedArchiveV1' or
            archive['seed_file_sha256']!=seed_sha or archive['contracts']!=cohort['contracts'] or
            archive['execution_authority']!='NONE' or archive['runtime_authority']!='NONE' or
            not archive['proof']['terminal_head_verified']):raise ValueError('archive_provenance')
    if archive['unavailable']:raise ValueError('archive_gap_requires_explicit_censored_cohort_not_silent_skip')


def continue_archive(cohort,seed,archive,archive_sha):
    module.validate(cohort)
    if seed['saved_at_ms']!=cohort['source_chain'][-1]['saved_at_ms']:raise ValueError('seed_clock_not_latest_cohort')
    if set(seed['histories'])!=set(archive['histories']):raise ValueError('archive_membership')
    windows=copy.deepcopy(seed['histories']);bundles=[];current=cohort
    clocks=sorted({r['close_time'] for rows in archive['histories'].values() for r in rows})
    originals={k:e['entry_sha256'] for k,e in cohort['events'].items()}
    for end in (clocks[i:i+12][-1] for i in range(0,len(clocks),12)):
        saved=current['source_chain'][-1]['saved_at_ms']
        for symbol,rows in archive['histories'].items():
            last=windows[symbol][-1]['close_time']
            additions=[r for r in rows if last<r['close_time']<=end]
            windows[symbol]=(windows[symbol]+additions)[-48:]
            if additions:saved=max(saved,max(r['received_at_ms'] for r in additions))
        value=dict(schema_version='SuccessorCommittedArchiveResearchBundleV1',histories=copy.deepcopy(windows),
            saved_at_ms=saved,contracts=archive['contracts'],archive_file_sha256=archive_sha,
            archive_head_sha256=archive['proof']['captured_head']['head_sha256'],close_cutoff_ms=end,
            runtime_authority='NONE',execution_authority='NONE')
        raw=canonical(value)+b'\n'
        if len(raw)>64*1024**2:raise ValueError('cold_bundle_bound')
        sha=digest(raw);current=module.advance(current,value,source_sha=sha,contracts=archive['contracts'])
        if current['unavailable']:raise ValueError('continuation_unavailable:'+json.dumps(current['unavailable'][:10]))
        if any(current['events'][k]['entry_sha256']!=h for k,h in originals.items()):raise ValueError('old_entry_seal_changed')
        bundles.append((sha,raw,value))
    return current,bundles


def main():
    p=argparse.ArgumentParser();p.add_argument('cohort',type=Path);p.add_argument('seed',type=Path)
    p.add_argument('archive',type=Path);p.add_argument('contracts',type=Path);p.add_argument('output_directory',type=Path)
    args=p.parse_args()
    if args.output_directory.exists():raise ValueError('new_immutable_directory_required')
    cohort=json.loads(args.cohort.read_bytes());module.validate(cohort)
    seed,seed_sha,hashes=load_source(args.seed,args.contracts)
    raw=args.archive.read_bytes()
    if len(raw)>96*1024**2:raise ValueError('archive_file_bound')
    archive=json.loads(raw);validate_archive(archive,cohort,seed_sha)
    if hashes!=cohort['contracts'] or seed_sha!=cohort['source_chain'][-1]['source_sha256']:raise ValueError('seed_chain')
    result,bundles=continue_archive(cohort,seed,archive,digest(raw))
    args.output_directory.mkdir()
    manifest=[]
    for i,(sha,bundle,_) in enumerate(bundles,1):
        filename='bundle_%02d.json'%i
        with (args.output_directory/filename).open('xb') as stream:stream.write(bundle)
        manifest.append(dict(path=filename,sha256=sha,bytes=len(bundle)))
    output=canonical(result)+b'\n'
    with (args.output_directory/'cohort.json').open('xb') as stream:stream.write(output)
    review=dict(summary(result),preserved_entry_seals=len(cohort['events']),archive_sha256=digest(raw),
        cohort_file_sha256=digest(output),bundles=manifest,archive_proof=archive['proof'])
    with (args.output_directory/'manifest.json').open('xb') as stream:stream.write(canonical(review)+b'\n')
    print(json.dumps({k:v for k,v in review.items() if k not in ('archive_proof','source_chain')}))

if __name__=='__main__':main()
