"""Read-only capture in existing dependency environment; isolated /tmp script."""
import subprocess
from pathlib import Path
STAGE=Path('/tmp/successor_impulse_origin_20261010')
CONTAINER='ix-trading-maintenance-1'
BASE='/tmp/successor_context_gaps_20261012'


def main():
    def run(args):return subprocess.run(['docker',*args],check=True)
    run(['exec',CONTAINER,'mkdir','-p',BASE])
    run(['cp',str(STAGE/'tools/audit_successor_context_gaps.py'),CONTAINER+':'+BASE+'/audit.py'])
    output='successor_context_gaps_20261012_v1.json'
    run(['exec',CONTAINER,'python3',BASE+'/audit.py',BASE+'/'+output])
    run(['cp',CONTAINER+':'+BASE+'/'+output,str(STAGE/output)])


if __name__=='__main__':main()
