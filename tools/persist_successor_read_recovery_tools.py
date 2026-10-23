"""Publish reviewed repair tooling only; no existing different file overwrite."""
import hashlib
import json
import os
from pathlib import Path
import shutil
ROOT=Path('/srv/ai-server/trading')
FILES=('deploy_successor_read_recovery.py','test_successor_read_recovery_demo.py',
       'verify_successor_read_recovery.py')
def main():
    stage=Path('/tmp/read_recovery_stage/tools')
    sources={name:stage/name for name in FILES}
    sources['verify_successor_read_recovery.py']=Path('/tmp/verify_successor_read_recovery.py')
    for name,source in sources.items():
        target=ROOT/'tools'/name
        if target.exists() and target.read_bytes()!=source.read_bytes():raise ValueError('different_existing_tool:'+name)
    proof={}
    for name,source in sources.items():
        target=ROOT/'tools'/name
        if not target.exists():
            pending=target.with_suffix('.read-tool-stage');shutil.copy2(source,pending)
            os.chmod(pending,0o644);pending.replace(target)
        proof[name]=hashlib.sha256(target.read_bytes()).hexdigest()
    print(json.dumps(dict(published=proof,no_runtime_policy_or_exchange_changes=True)))
if __name__=='__main__':main()
