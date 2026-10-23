"""Publish only migration documentation; never deploy working-tree CPC code."""
import hashlib
from pathlib import Path
import shutil
import sys

role = sys.argv[1]
assert role in {'source', 'mirror'}
root = Path('/mnt/SENG/trading' if role == 'source' else '/srv/ai-server/trading')
assert root.is_dir()
backup = Path('/var/tmp/20260909-stream-hub/docs-backup' if role == 'source' else '/tmp/stream-hub-docs-backup-20260909')
backup.mkdir(parents=True, exist_ok=True, mode=0o700)
names = ['STREAM_HUB_MIGRATION_STATUS_20260909.md', 'CURRENT_PROJECT_HANDOFF.md',
         'TRUENAS_197_AUDIT_AND_MIGRATION_PLAN_20260909.md']
for name in names:
    staged = Path('/tmp') / name
    target = root / 'docs/ops' / name
    assert staged.is_file()
    previous = backup / name
    if target.exists() and not previous.exists():
        shutil.copy2(target, previous)
    shutil.copyfile(staged, target)
    print(name, hashlib.sha256(target.read_bytes()).hexdigest())
heading = '## 2026-09-09 — Stream Hub target preparation; no production cutover'
signature = 'Signature: STREAM_HUB_COLD_COPY_RSYNC_COMPLETE_20260909'
incoming = Path('/tmp/CHANGELOG_AFTER_FULL_BACKUP.md').read_text(encoding='utf-8')
fragment = heading + incoming.split(heading, 1)[1]
assert signature in fragment and fragment.strip().endswith(signature)
changelog = root / 'CHANGELOG_AFTER_FULL_BACKUP.md'
previous = backup / changelog.name
if signature not in changelog.read_text(encoding='utf-8'):
    if not previous.exists():
        shutil.copy2(changelog, previous)
    with changelog.open('a', encoding='utf-8') as output:
        output.write('\n\n' + fragment.strip() + '\n')
print('DOCUMENTATION_PUBLISHED', role, 'backup', backup)
