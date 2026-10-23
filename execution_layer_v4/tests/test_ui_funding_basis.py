"""Missing funding must not become an authenticated zero via UI arithmetic."""
import importlib.util
import os
from pathlib import Path
import unittest

ROOT=Path(os.environ.get('TEST_FUNDING_UI_ROOT',Path(__file__).resolve().parents[2]))
SPEC=importlib.util.spec_from_file_location('funding_ui',ROOT/'execution_layer_v4/ui/app.py')
APP=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(APP)

class FundingBasisTests(unittest.TestCase):
    def test_historical_evidence_is_not_relabelled_fresh(self):
        import time
        now=int(time.time()*1000)
        row=self.row(engine='cpc_successor_entry_v2',closed_at='1970-01-01T00:00:00.030+00:00',
            funding_reconciliation=dict(status='RECONCILED_HISTORICAL',asof_ms=now,
                evidence_origin_ms=40,covered_until_ms=30,funding_cash_flow_usdt='-.1',
                funding_fee_usdt='.1',net_including_funding_asof_usdt='1.8',
                final_settlement=False,canonical_net_pnl_unchanged=True))
        out=APP.compact_closed_trade(APP.normalize_closed_trade(row))
        self.assertEqual(out['funding_data_status'],'RECONCILED_HISTORICAL')
        self.assertEqual(out['funding_reconciliation']['evidence_origin_ms'],40)
        self.assertEqual(out['net_pnl_usdt'],'1.9')
        source=(ROOT/'execution_layer_v4/ui/static/app.js').read_text(encoding='utf-8')
        self.assertIn('Geçmiş kanıt başlangıcı:',source)
    def test_verified_asof_funding_separate_net_and_compact_metadata(self):
        import time
        row=self.row(engine='cpc_successor_entry_v2',funding_reconciliation=dict(
            status='RECONCILED_AS_OF',asof_ms=int(time.time()*1000),funding_cash_flow_usdt='-.1',
            funding_fee_usdt='.1',net_including_funding_asof_usdt='1.8',
            final_settlement=False,canonical_net_pnl_unchanged=True))
        out=APP.compact_closed_trade(APP.normalize_closed_trade(row))
        self.assertEqual(out['net_pnl_usdt'],'1.9')
        self.assertEqual(out['funding_data_status'],'RECONCILED_AS_OF')
        self.assertEqual(out['funding_reconciliation']['net_including_funding_asof_usdt'],'1.8')
        row['funding_reconciliation']['asof_ms']-=900001
        out=APP.normalize_closed_trade(row)
        self.assertEqual(out['funding_data_status'],'NOT_RECONCILED')
        self.assertNotIn('funding_reconciliation',out)

    def row(self,**extra):
        return dict(realized_pnl_usdt='2',commission_usdt='.1',net_pnl_usdt='1.9',**extra)

    def test_successor_missing_funding_not_inferred_and_pnl_unchanged(self):
        row=self.row(engine='cpc_successor_entry_v2')
        result=APP.normalize_closed_trade(row)
        self.assertNotIn('funding_fee_usdt',result)
        self.assertEqual(result['funding_data_status'],'NOT_RECONCILED')
        self.assertEqual(result['net_pnl_basis'],'EXCLUDING_FUNDING')
        for k,v in row.items():self.assertEqual(result[k],v)

    def test_cohort_and_plan_lineage_each_exclude_inference(self):
        for extra in [dict(reporting_cohort_id='cpc_successor_v1'),
                      dict(source_plan=dict(engine='cpc_successor_entry_v2')),
                      dict(plan_snapshot=dict(engine='cpc_successor_entry_v2'))]:
            with self.subTest(extra=extra):
                self.assertNotIn('funding_fee_usdt',APP.normalize_closed_trade(self.row(**extra)))

    def test_reported_funding_is_preserved_but_not_declared_reconciled(self):
        for value in ['0','-.5',None,'']:
            result=APP.normalize_closed_trade(self.row(engine='cpc_successor_entry_v2',funding_fee_usdt=value))
            self.assertEqual(result['funding_fee_usdt'],value)
            self.assertEqual(result['funding_data_status'],'NOT_RECONCILED')
            self.assertEqual(result['net_pnl_usdt'],'1.9')

    def test_legacy_behavior_unchanged(self):
        result=APP.normalize_closed_trade(self.row(engine='legacy'))
        self.assertEqual(result['funding_fee_usdt'],'0.0')
        self.assertNotIn('funding_data_status',result)

    def test_bounded_api_retains_basis_and_frontend_shows_unknown(self):
        result=APP.compact_closed_trade(APP.normalize_closed_trade(self.row(engine='cpc_successor_entry_v2')))
        self.assertEqual(result['funding_data_status'],'NOT_RECONCILED')
        self.assertEqual(result['net_pnl_basis'],'EXCLUDING_FUNDING')
        source=(ROOT/'execution_layer_v4/ui/static/app.js').read_text(encoding='utf-8')
        self.assertIn("r.funding_data_status === 'NOT_RECONCILED' ? 'doğrulanmadı'",source)
        self.assertIn('Funding hariç',source)

if __name__=='__main__':unittest.main()
