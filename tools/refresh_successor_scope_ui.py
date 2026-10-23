"""Refresh only the existing UI gunicorn workers, not any container."""
import os
from pathlib import Path
import signal

rows={}
for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try:
        args=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        if 'gunicorn' not in args or 'app:app' not in args:continue
        status=(proc/'status').read_text().splitlines()
        parent=int(next(s.split()[1] for s in status if s.startswith('PPid:')))
        rows[int(proc.name)]=parent
    except (OSError,ValueError,UnicodeError):continue
masters=[pid for pid,parent in rows.items() if parent not in rows]
if len(masters)!=1:raise ValueError('exact_single_ui_master_required')
os.kill(masters[0],signal.SIGHUP)
print('refreshed_existing_ui_workers_only:'+str(masters[0]))
