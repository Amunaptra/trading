"""Documentation publication for bounded read-only heartbeat evidence."""
from pathlib import Path
import hashlib,shutil,os,json
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_zerebro_stop_20261018/notes')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    target=ROOT/'docs/ops/CURRENT_PROJECT_HANDOFF.md'
    if sha(target)!='ce74494ab17fc94c949f3cfffc7ad68e1a882a2a94bc177137676ea51eb16698':raise ValueError('concurrent_handoff_change')
    backup=ROOT/'data_lake/research/successor_zerebro_stop_20261018_v1/handoff_before_1600.md'
    if backup.exists():raise ValueError('immutable_backup')
    shutil.copy2(target,backup)
    pending=target.with_name(target.name+'.hb1600-pending')
    if pending.exists():raise ValueError('pending_exists')
    shutil.copy2(STAGE/'CURRENT_PROJECT_HANDOFF.md',pending);os.replace(pending,target)
    report=ROOT/'research_lab/reports/successor_zerebro_natural_stop_review_20261018.md'
    if report.exists():raise ValueError('report_exists')
    shutil.copy2(STAGE/report.name,report)
    print(json.dumps({'handoff_sha256':sha(target),'report_sha256':sha(report)}))
if __name__=='__main__':main()
