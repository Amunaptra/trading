"""Merge just this operation's sections into current remote docs; preserve others."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_rest_clock_docs_20261017')
BACKUP=ROOT/'backups/successor_rest_quote_clock_20261017T102942Z'
GUARDS={
    'execution_layer_v4/successor_demo_gateway_v2.py':'1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
    'execution_layer_v4/src/successor_demo_quotes_v2.py':'71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9',
    'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
    'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
    'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def guards():
    for name,pin in GUARDS.items():
        if sha(ROOT/name)!=pin:raise ValueError('concurrent_code_or_policy_change:'+name)


def main():
    if not (BACKUP/'before.json').is_file():raise ValueError('verified_operation_backup_required')
    guards();proof={}
    mapping={'report.md':'research_lab/reports/successor_rest_quote_clock_root_fix_20261017.md'}
    for path in (STAGE/'pack').rglob('*'):
        if path.is_file():mapping[str(path.relative_to(STAGE))]='data_lake/research/successor_rest_quote_clock_20261017_v1/'+str(path.relative_to(STAGE/'pack'))
    for source,target in mapping.items():
        dest=ROOT/target
        if dest.exists():
            if sha(dest)!=sha(STAGE/source):raise ValueError('refuse_changed_publication:'+target)
        else:
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/source,dest)
        proof[target]=sha(dest)
    for source,target in (('handoff_section.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                          ('changelog_section.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        dest=ROOT/target;before=dest.read_bytes();text=before.decode('utf-8-sig')
        section=(STAGE/source).read_text().strip();marker=section.splitlines()[0]
        if marker not in text:
            backup=BACKUP/'docs_before'/target;backup.parent.mkdir(parents=True,exist_ok=True)
            if backup.exists() and backup.read_bytes()!=before:raise ValueError('preserve_original_doc_backup')
            if not backup.exists():shutil.copy2(dest,backup)
            head,tail=text.split('\n',1)
            changed=head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n')
            pending=dest.with_name(dest.name+'.rest-clock-doc-stage')
            pending.write_text(changed,encoding='utf-8')
            if dest.read_bytes()!=before:raise ValueError('concurrent_doc_edit:'+target)
            pending.replace(dest)
        proof[target]=sha(dest)
    guards()
    manifest=BACKUP/'documentation_publication.json'
    manifest.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),files=proof,
        financial_runtime_unchanged=True),sort_keys=True,indent=2))
    print(json.dumps(dict(published_files=len(proof),backup=str(BACKUP),financial_runtime_unchanged=True,
        live_file_sha256=proof),sort_keys=True))


if __name__=='__main__':main()
