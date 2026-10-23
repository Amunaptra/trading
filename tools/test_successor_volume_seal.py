"""Read-only source ancestry tests against isolated collector candidate."""
from copy import deepcopy
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
NAME='tools.collect_successor_exit_integration_proof'
spec=importlib.util.spec_from_file_location(NAME,
    ROOT/'tmp/successor_volume_contract/collect_successor_exit_integration_proof.py')
candidate=importlib.util.module_from_spec(spec)
sys.modules[NAME]=candidate
spec.loader.exec_module(candidate)


class VolumeSealTests(unittest.TestCase):
    def fixture(self,root):
        baseline=dict(candidate.VOLUME_BASELINE)
        hashes={}
        for rel in candidate.VOLUME_HASHES:
            path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'new')
            hashes[rel]=hashlib.sha256(b'new').hexdigest()
        proof=dict(passed=True,tests=81,skips=0,original_hashes=baseline,installed_hashes=hashes,
            entry_ttl_unchanged_ms=15000,exchange_writes_by_tool=0,
            price_evidence_unchanged=True,financial_sources_unchanged=True,no_cached_close_admission=True)
        stage=dict(schema_version='SuccessorVolumeRetentionStageProofV1',passed=True,tests=125,skips=0,
            candidate_hashes=hashes,native_preimages=baseline,deployment_state='STAGING_ONLY',
            financial_rules_changed=False)
        parent=dict(passed=True,tests=54,installed_hashes=baseline)
        return hashes,proof,stage,parent

    def test_exact_generation_parent_and_current_source_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes,proof,stage,parent=self.fixture(root)
            with patch.object(candidate,'VOLUME_HASHES',hashes):
                self.assertTrue(candidate.volume_retention_valid(root,proof,stage,parent))
                self.assertFalse(candidate.volume_retention_valid(root,proof,stage,dict(parent,installed_hashes={})))
                (root/next(iter(hashes))).write_bytes(b'foreign')
                self.assertFalse(candidate.volume_retention_valid(root,proof,stage,parent))

    def test_missing_flags_failed_tests_skips_or_rule_changes_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);hashes,proof,stage,parent=self.fixture(root)
            with patch.object(candidate,'VOLUME_HASHES',hashes):
                for key,value in [('passed',False),('tests',80),('skips',1),('original_hashes',{}),
                    ('installed_hashes',{}),('entry_ttl_unchanged_ms',30000),('exchange_writes_by_tool',1),
                    ('price_evidence_unchanged',False),('financial_sources_unchanged',False),
                    ('no_cached_close_admission',False)]:
                    bad=deepcopy(proof);bad[key]=value
                    self.assertFalse(candidate.volume_retention_valid(root,bad,stage,parent),key)
                for key,value in [('tests',124),('skips',1),('candidate_hashes',{}),('native_preimages',{}),
                    ('financial_rules_changed',True),('deployment_state','LIVE')]:
                    bad=deepcopy(stage);bad[key]=value
                    self.assertFalse(candidate.volume_retention_valid(root,proof,bad,parent),key)


def load_tests(loader,standard,pattern):
    # Legacy import statements now resolve to the staged collector; main never runs.
    standard.addTests(loader.loadTestsFromName('tools.test_successor_integration_seal'))
    return standard


if __name__=='__main__':unittest.main()
