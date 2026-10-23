"""Use existing maintenance Python dependencies, isolated /tmp tests only."""
from pathlib import Path
import subprocess

STAGE=Path('/tmp/successor_impulse_origin_20261010')
CONTAINER='ix-trading-maintenance-1'
BASE='/tmp/successor_flow_owner_probe_20261012'
FILES=['research_lab/cpc_successor_v1/'+name for name in (
    'aggressor_flow_v1.py','aggressor_flow_observations_v2.py','public_5m_feed_v2.py',
    'entry_admission_v2.py','bar_volume_v3.py','run_coverage_feed_v2.py')]+[
    'tools/test_successor_flow_owner_v2.py','tools/probe_successor_flow_owner_v2.py']


def main():
    def run(args):return subprocess.run(['docker',*args],check=True)
    run(['exec',CONTAINER,'mkdir','-p',BASE+'/tools',BASE+'/research_lab/cpc_successor_v1'])
    for name in FILES:run(['cp',str(STAGE/name),CONTAINER+':'+BASE+'/'+name])
    proof='successor_flow_owner_nas_proof_20261012_v2.json'
    run(['exec','-e','SUCCESSOR_PROBE_ROOT=/srv/ai-server/trading',
         '-e','SUCCESSOR_PROBE_STAGE='+BASE,CONTAINER,'python3',BASE+'/tools/probe_successor_flow_owner_v2.py',BASE+'/'+proof])
    run(['cp',CONTAINER+':'+BASE+'/'+proof,str(STAGE/proof)])


if __name__=='__main__':main()
