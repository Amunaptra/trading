"""Scoped runtime DNS correction, V4 sync only; no NAS/service restart.

Docker recreation may regenerate these files. This is explicitly NOT durable
App configuration acceptance. All other project/Collector DNS stays untouched.
"""
from datetime import datetime, timezone
import hashlib
import argparse
import json
from pathlib import Path
import subprocess


def digest(raw):return hashlib.sha256(raw).hexdigest()


def render(raw, manager_options=False):
    old=raw.decode();lines=old.splitlines(keepends=True)
    servers=[line.split()[1] for line in lines if line.startswith('nameserver ')]
    if manager_options:
        if servers!=['192.168.100.254'] or any(line.startswith('options ') for line in lines):
            raise ValueError('exact_manager_dns_preimage_required')
        return (old.rstrip('\n')+'\noptions timeout:1 attempts:2 single-request-reopen\n').encode()
    if servers!=['8.8.8.8','4.4.4.4']:raise ValueError('exact_bad_dns_preimage_required')
    return ''.join(line.replace('nameserver 4.4.4.4','nameserver 8.8.4.4')
        if line.startswith('nameserver 4.4.4.4') else line for line in lines).encode()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--manager-options',action='store_true')
    parser.add_argument('--rollback',type=Path)
    args=parser.parse_args()
    root=Path('/mnt/SlotEng/Project/trading')
    if args.rollback:
        backup=args.rollback.resolve()
        if args.manager_options or backup.parent!=root/'backups' or not backup.name.startswith('successor_container_dns_'):
            raise ValueError('exact_dns_backup_required')
        proof=json.loads((backup/'proof.json').read_text())
        for target in proof['targets']:
            name=target['container']
            if name not in ('ix-trading-v4-manager-1','ix-trading-v4-sync-1'):
                raise ValueError('unexpected_rollback_container')
            row=json.loads(subprocess.check_output(['docker','inspect',name],text=True))[0]
            path=Path(row['ResolvConfPath']).resolve()
            if str(path)!=target['path']:raise ValueError('container_recreated_no_rollback')
            raw=(backup/(name+'.resolv.conf')).read_bytes()
            if digest(raw)!=target['original_sha256']:raise ValueError('backup_corrupt')
            current=digest(path.read_bytes())
            if current==target['original_sha256']:continue
            if current!=target['installed_sha256']:raise ValueError('resolver_changed_no_overwrite')
            path.write_bytes(raw)
        print(json.dumps(dict(rollback_verified=True,backup=str(backup),restarts=0,exchange_writes=0)))
        return
    names=('ix-trading-v4-manager-1',) if args.manager_options else ('ix-trading-v4-sync-1',)
    inspected=json.loads(subprocess.check_output(['docker','inspect',*names],text=True))
    changes=[]
    host_dns=Path('/etc/resolv.conf').read_bytes()
    for row in inspected:
        if row['Name'].lstrip('/') not in names:raise ValueError('unexpected_container')
        path=Path(row['ResolvConfPath']).resolve()
        expected=Path('/mnt/.ix-apps/docker/containers')/row['Id']/'resolv.conf'
        if path!=expected:raise ValueError('unexpected_container_resolver_path')
        raw=path.read_bytes()
        new=render(raw,args.manager_options)
        changes.append((row['Name'].lstrip('/'),path,raw,new))
    backup=root/'backups'/('successor_container_dns_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for name,path,raw,new in changes:(backup/(name+'.resolv.conf')).write_bytes(raw)
    changed=[]
    try:
        for name,path,raw,new in changes:
            if path.read_bytes()!=raw:raise ValueError('concurrent_dns_edit')
            path.write_bytes(new);changed.append((path,raw,new))
        if Path('/etc/resolv.conf').read_bytes()!=host_dns:raise ValueError('host_dns_drift')
    except BaseException:
        for path,raw,new in reversed(changed):
            if path.read_bytes()==new:path.write_bytes(raw)
        raise
    proof=dict(runtime_correction=True,durable_app_config_corrected=False,
        host_dns_unchanged=True,collector_and_other_projects_untouched=True,
        manager_dns_servers_unchanged=args.manager_options,
        restarts=0,exchange_writes=0,targets=[dict(container=name,path=str(path),
            original_sha256=digest(raw),installed_sha256=digest(path.read_bytes()))
            for name,path,raw,new in changes])
    (backup/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(backup),**proof)),flush=True)


if __name__=='__main__':main()
