"""Publish immutable evidence and merge only this operation's documentation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_quote_lifetime_docs_20261017')
BACKUP = ROOT/'backups/successor_quote_lifetime_boundary_20261017T111644Z'
PACK = ROOT/'data_lake/research/successor_claim_quote_age_20261017_v1'
GUARDS = {
    'execution_layer_v4/src/successor_demo_binding_v2.py': '1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176',
    'execution_layer_v4/src/successor_reservations_v2.py': '25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
    'execution_layer_v4/src/successor_dispatch_v2.py': 'fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960',
    'execution_layer_v4/successor_demo_gateway_v2.py': '1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
    'execution_layer_v4/src/successor_demo_quotes_v2.py': '71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9',
    'research_lab/cpc_successor_v1/entry_window_v2.py': 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
    'execution_layer_v4/config/settings.json': 'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
    'execution_layer_v4/config/successor_demo_activation_v2.json': '450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def guards():
    for name, pin in GUARDS.items():
        if sha(ROOT/name) != pin:
            raise ValueError('concurrent_code_or_policy_change:'+name)


def immutable_copy(source, dest):
    if dest.exists():
        if sha(source) != sha(dest):
            raise ValueError('refuse_changed_evidence:'+str(dest))
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    return sha(dest)


def main():
    if not (BACKUP/'before.json').is_file():
        raise ValueError('verified_runtime_backup_required')
    guards()
    mapping = {
        STAGE/'report.md': ROOT/'research_lab/reports/successor_quote_lifetime_root_fix_20261017.md',
        STAGE/'contract.md': ROOT/'docs/arch/cpc_successor_v1/QuoteLifetimeOwnershipContractV1.md',
    }
    for path in (STAGE/'pack').rglob('*'):
        if path.is_file():
            mapping[path] = PACK/path.relative_to(STAGE/'pack')
    frozen = Path('/tmp/successor_impulse_origin_20261010/successor_current_loss_delta_20261017_v1.json')
    if sha(frozen) != 'd33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f':
        raise ValueError('frozen_snapshot_changed')
    mapping[frozen] = PACK/'frozen_closures_snapshot.json'
    proof = {str(dest.relative_to(ROOT)): immutable_copy(source, dest)
             for source, dest in mapping.items()}
    for source, target in [('handoff_section.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                           ('changelog_section.md', 'CHANGELOG_AFTER_FULL_BACKUP.md')]:
        dest = ROOT/target
        before = dest.read_bytes()
        text = before.decode('utf-8-sig')
        section = (STAGE/source).read_text().strip()
        marker = section.splitlines()[0]
        if marker not in text:
            immutable_copy(dest, BACKUP/'docs_before'/target)
            head, tail = text.split('\n', 1)
            pending = dest.with_name(dest.name+'.quote-lifetime-doc-stage')
            pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'), encoding='utf-8')
            if dest.read_bytes() != before:
                raise ValueError('concurrent_doc_edit:'+target)
            pending.replace(dest)
        proof[target] = sha(dest)
    guards()
    manifest = dict(at=datetime.now(timezone.utc).isoformat(), files=proof,
                    financial_runtime_unchanged=True)
    receipt = BACKUP/'documentation_publication.json'
    if receipt.exists():
        raise ValueError('publication_receipt_exists')
    receipt.write_text(json.dumps(manifest, sort_keys=True, indent=2))
    print(json.dumps(dict(published_files=len(proof), backup=str(BACKUP),
                         financial_runtime_unchanged=True, files=proof), sort_keys=True))


if __name__ == '__main__':
    main()
