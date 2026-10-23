"""Same predeclared three-bar comparison, with ALL sealed archive sources.

Does not change original two-native-checkpoint CLI or hypothesis thresholds.
Reconstructs research bundles and verifies exact immutable bytes before use.
"""
import argparse
import json
from pathlib import Path
from tools.analyze_successor_unselected_formation import load_source
from tools.analyze_successor_formation_hypothesis import analyze
from tools.continue_successor_formation_archive import continue_archive,validate_archive,module
from tools.extract_successor_formation_archive import canonical,digest


def bounded(path,limit):
    if path.stat().st_size>limit:raise ValueError('research_file_bound')
    return path.read_bytes()


def verify_sources(previous,seed,archive,archive_sha,continued,bundles):
    """Rebuild from verified receipt archive; no missing-source acceptance."""
    expected,rebuilt=continue_archive(previous,seed,archive,archive_sha)
    module.validate(continued)
    # Checkpoints contain tuples in memory, JSON arrays after persistence.
    # Compare exact canonical JSON bytes, not Python tuple/list representation.
    if canonical(continued)!=canonical(expected):raise ValueError('continued_cohort_not_exact_archive_reconstruction')
    if len(bundles)!=len(rebuilt):raise ValueError('archive_bundle_count_mismatch')
    for raw,(sha,expected_raw,_) in zip(bundles,rebuilt):
        if digest(raw)!=sha or raw!=expected_raw:raise ValueError('archive_bundle_not_exact_reconstruction')
    expected_hashes=[s['source_sha256'] for s in previous['source_chain']]+[sha for sha,_,_ in rebuilt]
    if [s['source_sha256'] for s in continued['source_chain']]!=expected_hashes:
        raise ValueError('full_source_chain_mismatch')
    return [value for _,_,value in rebuilt]


def main():
    p=argparse.ArgumentParser();p.add_argument('previous_cohort',type=Path)
    p.add_argument('first',type=Path);p.add_argument('seed',type=Path);p.add_argument('archive',type=Path)
    p.add_argument('continuation_directory',type=Path);p.add_argument('contracts',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--hypothesis-contract',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise ValueError('immutable_new_output_required')
    previous=json.loads(bounded(args.previous_cohort,32*1024**2));module.validate(previous)
    sources=[];native_hashes=[]
    for path in (args.first,args.seed):
        value,sha,contracts=load_source(path,args.contracts)
        if contracts!=previous['contracts']:raise ValueError('native_source_contract_drift')
        sources.append(value);native_hashes.append(sha)
    if native_hashes!=[s['source_sha256'] for s in previous['source_chain']]:raise ValueError('previous_native_source_chain')
    archive_raw=bounded(args.archive,96*1024**2);archive=json.loads(archive_raw)
    validate_archive(archive,previous,native_hashes[-1])
    directory=args.continuation_directory;manifest=json.loads(bounded(directory/'manifest.json',1024**2))
    if manifest['archive_sha256']!=digest(archive_raw):raise ValueError('manifest_archive_mismatch')
    cohort_raw=bounded(directory/'cohort.json',32*1024**2)
    if manifest['cohort_file_sha256']!=digest(cohort_raw):raise ValueError('manifest_cohort_mismatch')
    bundles=[]
    for i,entry in enumerate(manifest['bundles'],1):
        if entry['path']!='bundle_%02d.json'%i:raise ValueError('bundle_path_identity')
        raw=bounded(directory/entry['path'],64*1024**2)
        if entry['bytes']!=len(raw) or entry['sha256']!=digest(raw):raise ValueError('manifest_bundle_mismatch')
        bundles.append(raw)
    continued=json.loads(cohort_raw)
    values=verify_sources(previous,sources[-1],archive,digest(archive_raw),continued,bundles)
    result=analyze(continued,sources+values)
    result.update(source_hashes=[s['source_sha256'] for s in continued['source_chain']],
        cohort_file_sha256=digest(cohort_raw),archive_file_sha256=digest(archive_raw),
        hypothesis_contract_sha256=digest(bounded(args.hypothesis_contract,1024**2)),
        archive_reconstruction_verified=True,original_entry_seals_preserved=len(previous['events']))
    raw=canonical(result)+b'\n'
    if len(raw)>32*1024**2:raise ValueError('hypothesis_report_bound')
    with args.output.open('xb') as stream:stream.write(raw)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','unavailable','source_hashes')}))

if __name__=='__main__':main()
