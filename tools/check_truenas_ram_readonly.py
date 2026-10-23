"""Read-only host reboot/RAM/service audit; no starts, writes or benchmarks."""
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime,timezone

def command(args,timeout=20):
    result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=timeout)
    if result.returncode:raise ValueError('command_failed:'+args[0]+':'+str(result.returncode))
    return result.stdout

def main():
    report=dict(checked_at=datetime.now(timezone.utc).isoformat(),read_only=True)
    memory={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key,value=line.split(':',1)
        if key in ('MemTotal','MemAvailable','MemFree','SwapTotal','SwapFree','Cached','SReclaimable'):
            memory[key+'_GiB']=round(int(value.split()[0])/1048576,3)
    report['memory']=memory
    report['uptime_seconds']=float(Path('/proc/uptime').read_text().split()[0])
    report['load_average']=Path('/proc/loadavg').read_text().split()[:3]
    try:
        dmi=command(['dmidecode','-t','memory']);devices=[]
        for block in dmi.split('Memory Device')[1:]:
            fields={}
            for line in block.splitlines():
                if ':' not in line:continue
                key,value=line.strip().split(':',1)
                if key in ('Size','Locator','Bank Locator','Type','Speed','Configured Memory Speed','Manufacturer'):
                    fields[key]=value.strip()
            devices.append(fields)
        report['memory_slots']=devices
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:report['memory_slots_error']=type(exc).__name__
    logs=command(['journalctl','-k','-b','--no-pager','-n','2500'])
    report['boot_memory_hardware_errors']=[line for line in logs.splitlines() if re.search(
        r'out of memory|oom-kill|killed process|hardware error|machine check|memory failure|EDAC.*(error|fail)',line,re.I)][-30:]
    report['pools']=command(['zpool','status','-x']).strip()
    names=command(['docker','ps','-a','--format','{{.Names}}']).splitlines()
    items=json.loads(command(['docker','inspect',*names])) if names else []
    report['containers']=[dict(name=row['Name'].lstrip('/'),status=row['State']['Status'],
        started_at=row['State']['StartedAt'],finished_at=row['State']['FinishedAt'],
        exit_code=row['State']['ExitCode'],oom_killed=row['State']['OOMKilled'],
        restart_count=row['RestartCount'],restart_policy=row['HostConfig']['RestartPolicy']['Name'],
        health=row['State'].get('Health',{}).get('Status'),memory_limit_GiB=round(row['HostConfig']['Memory']/1073741824,3))
        for row in items]
    report['resource_usage']=[json.loads(line) for line in command(['docker','stats','--no-stream','--format','json']).splitlines()]
    try:
        apps=json.loads(command(['midclt','call','app.query']))
        report['apps']=[dict(name=app.get('name',app.get('id')),state=app.get('state')) for app in apps]
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:report['apps_error']=type(exc).__name__
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
