"""Scoped Project ACL repair authorized by operator; preserves numeric ownership."""
import json
import pathlib
import subprocess
from truenas_api_client import Client

ROOT = pathlib.Path('/mnt/SlotEng/Project')
BACKUP = pathlib.Path('/var/tmp/project-acl-before-20260910')
SERVICES = {'trading': 1000, 'stream-hub': 568, 'machine-track-pro': 0,
            'merit-slot-tech': 0, 'merit-slot-tech-access': 0}

def ace(uid, perm='FULL_CONTROL', inherit=True):
    return {'tag': 'USER', 'id': uid, 'type': 'ALLOW', 'perms': {'BASIC': perm},
            'flags': {'BASIC': 'INHERIT' if inherit else 'NOINHERIT'}}

def main():
    BACKUP.mkdir(mode=0o700, exist_ok=False)
    with Client() as c:
        paths = [ROOT] + [ROOT / name for name in SERVICES]
        for p in paths:
            assert p.is_dir() and not p.is_symlink(), str(p)
            (BACKUP / (p.name + '.json')).write_text(json.dumps(c.call('filesystem.getacl', str(p))))
        (BACKUP / 'share.json').write_text(json.dumps(c.call('sharing.smb.getacl', {'share_name': 'Project'})))
        datasets = subprocess.check_output(['zfs','list','-r','-t','filesystem','-H','-o','name','SlotEng/Project'],text=True).splitlines()
        (BACKUP / 'properties.txt').write_text(subprocess.check_output(['zfs','get','-r','acltype,aclmode,aclinherit','SlotEng/Project'],text=True))
        for ds in datasets:
            subprocess.run(['zfs','snapshot',ds+'@before-acl-repair-20260910'],check=True)
        # Restrict SMB first, so no broad share principals remain during repair.
        c.call('sharing.smb.setacl', {'share_name':'Project','share_acl':[
            {'ae_perm':'FULL','ae_type':'ALLOWED','ae_who_id':{'id_type':'USER','id':u}}
            for u in [3001,3002]]})
        base = [ace(u) for u in [0,3001,3002]]
        c.call('filesystem.setacl', {'path':str(ROOT),'dacl':base+[ace(1000,'TRAVERSE',False),ace(568,'TRAVERSE',False)],'options':{'recursive':False}}, job=True)
        for name, uid in SERVICES.items():
            ds = 'SlotEng/Project/'+name
            if ds in datasets:
                c.call('pool.dataset.update',ds,{'acltype':'NFSV4','aclmode':'PASSTHROUGH'})
            acl = base + ([ace(uid,'MODIFY')] if uid else [])
            c.call('filesystem.setacl', {'path':str(ROOT/name),'dacl':acl,'options':{'recursive':True,'traverse':False}}, job=True)
            print(json.dumps({'path':str(ROOT/name),'acl':'NFS4','done':True}),flush=True)
        print('PROJECT_ACL_COMPLETE',flush=True)

if __name__ == '__main__':
    main()
