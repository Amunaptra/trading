"""Cold Merit application/access migration; operator authorized both components."""
import json
import pathlib
import sqlite3
import sys
from truenas_api_client import Client

ROOT=pathlib.Path('/mnt/SlotEng/Project/merit-slot-tech')
ACCESS=pathlib.Path('/mnt/SlotEng/Project/merit-slot-tech-access')

def main():
    with Client() as c:
        if sys.argv[1]=='main':
            db=sqlite3.connect('file:'+str(ROOT/'data/merit_slot_tech.db')+'?mode=ro',uri=True)
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            print('SQLITE_INTEGRITY_OK',flush=True)
            config=json.loads((ROOT/'.migration/20260910/compose.staging.json').read_text())
            result=c.call('app.create',{'app_name':'merit-slot-tech','custom_app':True,'custom_compose_config':config})
        elif sys.argv[1]=='access':
            assert (ACCESS/'state/tailscaled.state').is_file()
            config={'services':{
                'tailscale':{'image':'tailscale/tailscale:v1.102.3','pull_policy':'never','hostname':'merit-slot-tech',
                    'environment':{'TS_AUTH_ONCE':'true','TS_STATE_DIR':'/var/lib/tailscale','TS_USERSPACE':'true'},
                    'restart':'unless-stopped','volumes':[str(ACCESS/'state')+':/var/lib/tailscale']},
                'proxy':{'image':'caddy:2.10-alpine','pull_policy':'never','network_mode':'service:tailscale',
                    'depends_on':{'tailscale':{'condition':'service_started'}},'restart':'unless-stopped',
                    'command':['caddy','reverse-proxy','--from',':3000','--to','http://192.168.100.197:3000']}}}
            result=c.call('app.create',{'app_name':'merit-slot-tech-access','custom_app':True,'custom_compose_config':config})
        else: raise ValueError('Unknown action')
        print(json.dumps({'job':result}))

if __name__=='__main__':main()
