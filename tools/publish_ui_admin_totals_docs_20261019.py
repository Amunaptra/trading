"""Publish only this deployment note; preserve newer remote handoff entries."""
from pathlib import Path
import hashlib,os,shutil
ROOT=Path('/mnt/SlotEng/Project/trading')
B=ROOT/'backups/v4_ui_admin_totals_20261018T210933Z'
notes={
'docs/ops/CURRENT_PROJECT_HANDOFF.md':'''## 2026-10-19 local — User-requested UI totals/session patch

Read research_lab/reports/v4_ui_admin_totals_20261019.md. Three UI files only,
backup backups/v4_ui_admin_totals_20261018T210933Z with rollback receipt/script.
Filtered-before-page bounded totals now visible, browser12closes net1.0802.
V4-specific sessioncookie, username trim; credentials untouched. Actual user
password rejection not reproduced/verified; humanretry pending, do notclaimfixed.
13localtests/4installedimagechecksPASS; initialstagingfailures disclosedinreport.
UIworkerHUPonly, managerPID1264621unchanged. Economicgoal stillOPEN.

''',
'CHANGELOG_AFTER_FULL_BACKUP.md':'''## 2026-10-19 local — UI-only admin-session isolation and totals

Userrequested;app.py/static/app.js/templates/index.html pinnedpublish,
backupv4_ui_admin_totals_20261018T210933Z. Exactboundedfilteredtotals added;
cookiev4_admin_session/username trim, authsecret/hash/passwordunchanged.
Actualcredentialissueconfirmationpending.13local/4installedchecksPASS,
browser12closesnet1.0802. UIHUPonly/noengine/DB/order/riskchanges.
Report research_lab/reports/v4_ui_admin_totals_20261019.md includes limits/rollback.

'''}
for name,note in notes.items():
    path=ROOT/name;raw=path.read_bytes();title,tail=raw.split(b'\n',1)
    dest=B/'docs_before'/name;dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as f:f.write(raw)
    if path.read_bytes()!=raw:raise ValueError('concurrent_doc_change')
    pending=path.with_name(path.name+'.ui-doc-pending')
    with pending.open('xb') as f:f.write(title+b'\n\n'+note.encode()+tail);f.flush();os.fsync(f.fileno())
    os.replace(pending,path)
target=ROOT/'research_lab/reports/v4_ui_admin_totals_20261019.md'
if target.exists():raise ValueError('report_exists')
shutil.copy2('/tmp/v4_ui_admin_totals_20261019/report.md',target)
print('deployment docs published; existing remote history preserved')
