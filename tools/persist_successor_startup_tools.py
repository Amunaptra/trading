"""Install incident helpers only after preserving any existing live helper."""
from pathlib import Path
import os
import shutil

root = Path('/mnt/SlotEng/Project/trading')
stage = Path('/tmp/successor_startup_docs')
backup = root/'backups/successor_feed_startup_20261005T205212Z'
for name in ('repair_successor_feed_startup.py', 'diagnose_successor_feed_boot.py',
             'publish_successor_startup_docs.py', 'persist_successor_startup_tools.py',
             'publish_successor_quote_docs.py'):
    target = root/'tools'/name
    source = stage/'tools'/name
    if not source.is_file():
        raise ValueError('missing_stage:' + name)
    if target.exists() and target.read_bytes() != source.read_bytes():
        retained = backup/'tools'/name
        retained.parent.mkdir(exist_ok=True)
        if retained.exists():
            raise ValueError('existing_backup_collision:' + name)
        shutil.copy2(target, retained)
    pending = target.with_name(target.name + '.startup-stage')
    shutil.copyfile(source, pending)
    os.chmod(pending, target.stat().st_mode & 0o777 if target.exists() else 0o644)
    pending.replace(target)
print('startup_tools_installed_without_runtime_or_policy_change')
