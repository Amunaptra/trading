"""Publish operator scope documents only; preserve unrelated live sections."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import shutil

from tools.publish_successor_full_docs import first_section, merge_section

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/single_leg_scope_20261016')
DRAFT = 'docs/arch/strategy_acquisition_v1/DatedSpotBasisScopeDecisionDraftV1.md'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    names = (DRAFT, 'docs/ops/CURRENT_PROJECT_HANDOFF.md', 'CHANGELOG_AFTER_FULL_BACKUP.md')
    before = {name: digest(ROOT / name) for name in names}
    if before[DRAFT] != '46d03af90e41dc1d0b5962b7e9536a695ef855f7182c37aeed5ea29e5e9d58be':
        raise RuntimeError('scope_draft_changed_since_review')
    content = {DRAFT: (STAGE / 'scope.md').read_text(encoding='utf-8-sig')}
    for name in names[1:]:
        content[name] = merge_section(
            (ROOT / name).read_text(encoding='utf-8-sig'),
            first_section((STAGE / name).read_text(encoding='utf-8-sig')),
        )
    backup = ROOT / 'backups' / ('single_leg_scope_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for name in names:
        saved = backup / name
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, saved)
    if any(digest(ROOT / name) != before[name] for name in names):
        raise RuntimeError('concurrent_document_change')
    for name in names:
        target = ROOT / name
        pending = target.with_name(target.name + '.scope-pending')
        pending.write_text(content[name], encoding='utf-8')
        pending.chmod(target.stat().st_mode & 0o777)
        pending.replace(target)
    manifest = dict(original_hashes=before,
                    published_hashes={name: digest(ROOT / name) for name in names},
                    scope='single_leg_perpetual_only', runtime_changed=False)
    (backup / 'publication.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(backup)


if __name__ == '__main__':
    main()
