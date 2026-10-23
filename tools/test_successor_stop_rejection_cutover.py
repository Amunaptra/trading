"""An existing unknown claim may be preserved, never fabricated or cleared."""
import copy
import unittest
from execution_layer_v4.tests import test_successor_stop_moves_v2 as fixtures
from tools.deploy_successor_stop_moves import pending_refresh_evidence


class PendingRefreshTests(unittest.TestCase):
    def case(self):
        helper=fixtures.StopMoveTests(); self.addCleanup(helper.doCleanups)
        ledger, identity, meta, position, request, row, client, order=helper.case()
        helper.claim(ledger,identity,request,position)
        return ledger.active()

    def test_original_cutover_still_refuses_pending(self):
        with self.assertRaises(ValueError): pending_refresh_evidence(self.case())

    def test_opt_in_returns_exact_detached_claim_without_mutation(self):
        rows=self.case(); before=copy.deepcopy(rows)
        result=pending_refresh_evidence(rows,allowed=True)
        self.assertEqual(result[rows[0]['candidate_id']],rows[0]['pending_stop_move'])
        self.assertEqual(rows,before)
        result[rows[0]['candidate_id']]['sequence']=999
        self.assertEqual(rows,before)

    def test_foreign_entry_pending_cannot_cross_refresh(self):
        rows=self.case(); rows[0]['pending_stop_move']['entry_order_id']=999
        with self.assertRaises(ValueError): pending_refresh_evidence(rows,allowed=True)


if __name__=='__main__': unittest.main()
