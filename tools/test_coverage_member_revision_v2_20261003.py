import copy
import json
from pathlib import Path
import unittest

from tools.deploy_coverage_feed_v2_20261002 import derive_compose
from tools.deploy_coverage_member_revision_v2_20261003 import check_revision, revise_compose, OLD, NEW
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import digest


class MemberRevisionTests(unittest.TestCase):
    def manifests(self):
        old=json.loads(Path(OLD).read_text());new=json.loads(Path(NEW).read_text())
        return old,new

    def test_exact_approved_delta(self):
        old,new=self.manifests()
        check_revision(old,new,new['selected_at_ms'])
        self.assertEqual(len(new['symbols']),32)
        self.assertEqual(old['retained_symbols'],new['retained_symbols'])

    def test_other_symbol_change_or_fake_readiness_fails_even_resealed(self):
        old,new=self.manifests()
        for key,value in [('parent_membership_sha256','bad'),('membership_revision','bad')]:
            x=copy.deepcopy(new);x[key]=value
            x['membership_sha256']=digest({k:v for k,v in x.items() if k!='membership_sha256'})
            with self.assertRaises(ValueError):check_revision(old,x,x['selected_at_ms'])
        x=copy.deepcopy(new);x['replacement_evidence']['context_ready']=False
        x['membership_sha256']=digest({k:v for k,v in x.items() if k!='membership_sha256'})
        with self.assertRaises(ValueError):check_revision(old,x,x['selected_at_ms'])

    def test_only_readonly_manifest_mount_and_argument_change(self):
        old=derive_compose(json.loads(Path('deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json').read_text())['custom_compose_config'])
        original=copy.deepcopy(old);new=revise_compose(old)
        self.assertEqual(old,original)
        a,b=old['services']['feed'],new['services']['feed']
        self.assertEqual({k:v for k,v in a.items() if k not in ('command','volumes')},
                         {k:v for k,v in b.items() if k not in ('command','volumes')})
        self.assertEqual(a['command'][:6]+a['command'][7:],b['command'][:6]+b['command'][7:])
        self.assertTrue(b['command'][6].endswith(NEW))
        self.assertEqual([v for v in a['volumes'] if v.endswith(':rw')],
                         [v for v in b['volumes'] if v.endswith(':rw')])
        for v in a['volumes']:
            if OLD not in v:self.assertIn(v,b['volumes'])

    def test_owner_or_resource_drift_fails(self):
        old=derive_compose(json.loads(Path('deploy/truenas/cpc_successor_entry_feed_pilot_v2_app.json').read_text())['custom_compose_config'])
        for key,value in [('mem_limit','4g'),('read_only',False),('command',['other'])]:
            x=copy.deepcopy(old);x['services']['feed'][key]=value
            with self.assertRaises(ValueError):revise_compose(x)


if __name__=='__main__':unittest.main()
