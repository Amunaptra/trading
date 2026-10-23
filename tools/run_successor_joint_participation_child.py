import subprocess
import sys
from pathlib import Path
STAGE=Path('/tmp/successor_impulse_origin_20261010');CONTAINER='ix-trading-maintenance-1'
BASE='/tmp/successor_joint_participation_20261012'


def main():
    def run(args):return subprocess.run(['docker',*args],check=True)
    run(['exec',CONTAINER,'mkdir','-p',BASE])
    if sys.argv[1:]==['--tests']:
        for name in ('analyze_successor_joint_participation.py','test_successor_joint_participation.py'):
            run(['cp',str(STAGE/'tools'/name),CONTAINER+':'+BASE+'/'+name])
        code="import sys;sys.path.insert(0,'/srv/ai-server/trading');import tools;tools.__path__=['"+BASE+"',*tools.__path__];import unittest;s=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_joint_participation');r=unittest.TextTestRunner(verbosity=2).run(s);sys.exit(0 if r.wasSuccessful() else 1)"
        run(['exec',CONTAINER,'python3','-c',code]);return
    for name in ('analyze_successor_joint_participation.py','capture_successor_joint_participation.py'):
        run(['cp',str(STAGE/'tools'/name),CONTAINER+':'+BASE+'/'+name])
    run(['cp',str(STAGE/'successor_selection_paths_20261011_v1.json'),CONTAINER+':'+BASE+'/successor_selection_paths_20261011_v1.json'])
    run(['exec',CONTAINER,'python3',BASE+'/capture_successor_joint_participation.py'])
    name='successor_joint_participation_20261012_v1.json'
    run(['cp',CONTAINER+':'+BASE+'/'+name,str(STAGE/name)])


if __name__=='__main__':main()
