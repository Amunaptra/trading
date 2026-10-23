"""Update only two persisted Trading DNS fields, never invoke compose/up/down.

Uses the installed TrueNAS custom-App config writer; verifies stored/rendered
config and unchanged Docker identities. No NAS-global configuration mutation.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

OPTIONS=['timeout:1','attempts:2','single-request-reopen']
SERVERS=['8.8.8.8','8.8.4.4']


def planned(old):
    new=copy.deepcopy(old)
    services=new['services'];manager=services['v4-manager'];sync=services['v4-sync']
    if manager.get('dns')!=['192.168.100.254']:
        raise ValueError('manager_dns_owner_changed')
    if manager.get('dns_opt') not in (None,OPTIONS) or sync.get('dns') not in (None,SERVERS):
        raise ValueError('dns_configuration_drift')
    manager['dns_opt']=list(OPTIONS);sync['dns']=list(SERVERS)
    check=copy.deepcopy(new)
    for service,key in (('v4-manager','dns_opt'),('v4-sync','dns')):
        if key in old['services'][service]:check['services'][service][key]=old['services'][service][key]
        else:check['services'][service].pop(key)
    if check!=old:raise ValueError('unrelated_compose_change')
    return new


def call(method,*args):
    return json.loads(subprocess.check_output(['midclt','call',method,*args],text=True))


def identities():
    ids=subprocess.check_output(['docker','ps','-aq','--filter','label=com.docker.compose.project=ix-trading'],text=True).split()
    if not ids:raise ValueError('trading_containers_missing')
    rows=json.loads(subprocess.check_output(['docker','inspect',*ids],text=True))
    return {r['Name']:dict(id=r['Id'],started=r['State']['StartedAt'],restarts=r['RestartCount']) for r in rows}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--rollback',type=Path)
    args=parser.parse_args()
    from middlewared.plugins.apps.ix_apps.lifecycle import update_app_config,get_rendered_template_config_of_app
    root=Path('/mnt/SlotEng/Project/trading')
    app=call('app.get_instance','trading')
    if app.get('custom_app') is not True:raise ValueError('custom_trading_app_required')
    version=app['version'];old=call('app.config','trading');before=identities()
    host_dns=hashlib.sha256(Path('/etc/resolv.conf').read_bytes()).hexdigest()
    if args.rollback:
        backup=args.rollback.resolve()
        if backup.parent!=root/'backups' or not backup.name.startswith('successor_dns_persistent_'):
            raise ValueError('exact_persistent_backup_required')
        saved=json.loads((backup/'compose.before.json').read_text())
        if old!=planned(saved):raise ValueError('compose_changed_no_rollback')
        new=saved
    else:
        new=planned(old)
        if new==old:
            print(json.dumps(dict(already_installed=True,restarts=0,exchange_writes=0)))
            return
        backup=root/'backups'/('successor_dns_persistent_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(mode=0o700)
        for name,value in (('compose.before.json',old),('compose.after.json',new)):
            target=backup/name;target.write_text(json.dumps(value,indent=2));target.chmod(0o600)
        import yaml
        candidate=backup/'compose.validation.yaml'
        candidate.write_text(yaml.safe_dump(new));candidate.chmod(0o600)
        validated=subprocess.run(['docker','compose','-p','ix-trading','-f',str(candidate),'config','--quiet'],
                                 capture_output=True,text=True)
        if validated.returncode:raise ValueError('compose_validation_failed_no_update')
    if call('app.config','trading')!=old or identities()!=before:
        raise ValueError('concurrent_app_or_container_change')
    try:
        update_app_config('trading',version,new,custom_app=True)
        if call('app.config','trading')!=new or get_rendered_template_config_of_app('trading',version)!=new:
            raise ValueError('stored_or_rendered_config_mismatch')
        if identities()!=before:raise ValueError('unexpected_container_recreation')
        if hashlib.sha256(Path('/etc/resolv.conf').read_bytes()).hexdigest()!=host_dns:
            raise ValueError('host_dns_changed')
    except BaseException:
        current=call('app.config','trading')
        if current in (old,new):update_app_config('trading',version,old,custom_app=True)
        raise
    proof=dict(persisted_config_verified=True,rollback=bool(args.rollback),version=version,
        changed_fields=['v4-manager.dns_opt','v4-sync.dns'],containers_unchanged=True,
        host_dns_unchanged=True,collector_config_unchanged=True,restarts=0,exchange_writes=0,
        recreation_acceptance_proven=False)
    (backup/('rollback-proof.json' if args.rollback else 'proof.json')).write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(backup),**proof)),flush=True)


if __name__=='__main__':main()
