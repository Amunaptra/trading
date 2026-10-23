"""GET-only actual-network probe of exact staged transport, never an install."""
import argparse
import importlib
import json
from pathlib import Path
import sys
import types
from tools.stage_successor_dns import FILES, PREIMAGE, sha

ROOT=Path('/srv/ai-server/trading')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--proof',type=Path,required=True)
    options=parser.parse_args()
    proof=json.loads(options.proof.read_text())
    if (options.proof.resolve().parent.parent!=ROOT/'backups'
            or proof.get('passed') is not True or proof.get('tests')!=354
            or proof.get('skips')!=0 or set(proof.get('hashes',{}))!=set(FILES)
            or proof.get('baseline')!={FILES[0]:PREIMAGE}
            or sha(ROOT/FILES[0])!=PREIMAGE):raise ValueError('exact_354_stage_required')
    staged=lambda rel:options.proof.parent/Path(rel).parent.name/Path(rel).name
    if any(sha(staged(rel))!=proof['hashes'][rel] for rel in FILES):
        raise ValueError('staged_dns_source_drift')
    # New helper before its importing transport; this interpreter only.
    for rel in (FILES[1],FILES[0]):
        name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
        owner=importlib.import_module(parent);module=types.ModuleType(name)
        module.__package__=parent;module.__file__=str(staged(rel))
        sys.modules[name]=module;setattr(owner,attr,module)
        exec(compile(staged(rel).read_bytes(),module.__file__,'exec'),module.__dict__)
    from tools import probe_successor_cohort_reads as probe
    print(json.dumps(dict(staged_proof=str(options.proof),staged_hashes=proof['hashes'],
                          runtime_authority='NONE',exchange_writes=0)),flush=True)
    sys.argv=[sys.argv[0]]
    probe.main(staged_evidence=dict(proof=str(options.proof),hashes=proof['hashes'],tests=354))


if __name__=='__main__':main()
