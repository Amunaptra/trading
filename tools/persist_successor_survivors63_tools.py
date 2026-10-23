"""Persist only new operational helpers; reject unexpected existing edits."""
import os
from pathlib import Path
import shutil

ROOT=Path('/mnt/SlotEng/Project/trading')
FILES={
 'observe_successor_survivors63.py':Path('/tmp/observe_successor_survivors63.py'),
 'finalize_successor_survivors63.py':Path('/tmp/finalize_successor_survivors63.py'),
 'refresh_successor_scope_ui.py':Path('/tmp/refresh_successor_scope_ui.py'),
 'publish_successor_survivors63_docs.py':Path('/tmp/successor63-docs/tools/publish_successor_survivors63_docs.py'),
 'persist_successor_survivors63_tools.py':Path('/tmp/persist_successor_survivors63_tools.py')}
for name,source in FILES.items():
    target=ROOT/'tools'/name
    if not source.is_file():raise ValueError('helper_stage_missing:'+name)
    if target.exists() and target.read_bytes()!=source.read_bytes():raise ValueError('unexpected_existing_helper:'+name)
for name,source in FILES.items():
    target=ROOT/'tools'/name;pending=target.with_name(target.name+'.helper-stage')
    shutil.copyfile(source,pending);os.chmod(pending,0o644);pending.replace(target)
print('persisted_only_operational_helpers_no_runtime_change')
