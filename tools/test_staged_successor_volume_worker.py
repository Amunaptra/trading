"""Production-shaped import graph with staged source only; mocked transports."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import sys
import unittest

if __name__=='__main__':
    import research_lab.cpc_successor_v1 as package
    package.__path__.insert(0,str(Path('/tmp/successor_semantic_contract_stage/research_lab/cpc_successor_v1')))
    names=['research_lab.cpc_successor_v1.tests.test_public_5m_feed_v2',
        'research_lab.cpc_successor_v1.tests.test_five_minute_source_v2',
        'research_lab.cpc_successor_v1.tests.test_entry_admission_v2',
        'research_lab.cpc_successor_v1.tests.test_history_checkpoint_v2',
        'research_lab.cpc_successor_v1.tests.test_history_checkpoint_worker_v2',
        'research_lab.cpc_successor_v1.tests.test_full_universe_core',
        'research_lab.cpc_successor_v1.tests.test_public_socket_shards_v2',
        'research_lab.cpc_successor_v1.tests.test_coverage_worker_v2',
        'tools.test_successor_volume_ingestion','tools.test_successor_bar_volume_v3',
        'tools.test_successor_volume_worker']
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    result=unittest.TextTestRunner().run(suite)
    if result.wasSuccessful():
        stage=Path('/tmp/successor_semantic_contract_stage')
        native=Path('/srv/ai-server/trading')
        names=['research_lab/cpc_successor_v1/public_5m_feed_v2.py',
               'research_lab/cpc_successor_v1/entry_admission_v2.py',
               'research_lab/cpc_successor_v1/bar_volume_v3.py']
        def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
        proof=dict(schema_version='SuccessorVolumeRetentionStageProofV1',
            generated_at=datetime.now(timezone.utc).isoformat(),passed=True,
            tests=result.testsRun,skips=len(result.skipped),
            candidate_hashes={name:sha(stage/name) for name in names},
            native_preimages={name:sha(native/name) for name in names[:2]},
            tests_hashes={name:sha(stage/name) for name in
                ('tools/test_successor_volume_worker.py','tools/test_successor_volume_ingestion.py',
                 'tools/test_successor_bar_volume_v3.py','tools/test_staged_successor_volume_worker.py')},
            deployment_state='STAGING_ONLY',financial_rules_changed=False,
            evidence_scope='Mocked regression and temporary worker checkpoint; not exchange fill or economic performance')
        output=Path('/tmp/successor-volume-staging-proof.json')
        pending=output.with_suffix('.pending')
        pending.write_text(json.dumps(proof,indent=2),encoding='utf-8')
        pending.replace(output)
        print(json.dumps(proof),flush=True)
    sys.exit(not result.wasSuccessful())
