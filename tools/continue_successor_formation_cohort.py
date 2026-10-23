"""Cold immutable cohort continuation; no daemon, orders or market requests."""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
from tools.analyze_successor_unselected_formation import analyze,load_source
from tools.test_successor_geometry_owner_chain import name
module=importlib.import_module(name+'.formation_cohort_v3')


def summary(cohort):
    module.validate(cohort);events=list(cohort['events'].values())
    known=[e for e in events if e['entry']['features'] is not None]
    full=[e for e in known if e['entry']['features']['formation_volume']['quality']=='COMPLETE']
    return dict(schema_version=cohort['schema_version'],events=len(events),known_entry_features=len(known),
        complete_formation_volume_events=len(full),
        complete_volume_with_three_followup=sum(e['followup']['observed_followup_bars']>=3 for e in full),
        observed_three_followup=sum(e['followup']['observed_followup_bars']>=3 for e in events),
        source_chain=cohort['source_chain'],new_events=cohort['last_new_events'],unavailable=cohort['unavailable'],
        economic_validation=False,execution_authority='NONE',exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('first',type=Path);p.add_argument('next',type=Path)
    p.add_argument('contracts',type=Path);p.add_argument('output',type=Path);p.add_argument('--previous',type=Path)
    args=p.parse_args()
    if args.output.exists():raise ValueError('new_immutable_output_required')
    if args.previous:
        if args.previous.stat().st_size>32*1024**2:raise ValueError('cohort_file_bound')
        cohort=json.loads(args.previous.read_text(encoding='utf-8'));module.validate(cohort)
    else:
        first,source_sha,hashes=load_source(args.first,args.contracts)
        cohort=module.bootstrap(analyze(first,include_state=True),source_sha=source_sha,contracts=hashes)
    original={k:e['entry_sha256'] for k,e in cohort['events'].items()}
    value,source_sha,hashes=load_source(args.next,args.contracts)
    result=module.advance(cohort,value,source_sha=source_sha,contracts=hashes)
    if any(result['events'][k]['entry_sha256']!=sha for k,sha in original.items()):raise ValueError('original_feature_seal_changed')
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(dict(summary(result),preserved_original_entry_seals=len(original),
        cohort_source_sha256=hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest())))

if __name__=='__main__':main()
