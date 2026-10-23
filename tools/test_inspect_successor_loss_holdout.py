import unittest
from tools.inspect_successor_loss_holdout import select


def row(candidate,opened,closed):
    return dict(successor_candidate_id=candidate,engine='cpc_successor_entry_v2',
        evaluation_eligible=True,opened_at=opened,closed_at=closed)


class HoldoutTests(unittest.TestCase):
    def test_old_entry_with_later_close_is_not_holdout(self):
        cutoff='2026-10-09T18:53:11+00:00'
        model=dict(closed_trades=[row('old','2026-10-09T18:00:00+00:00','2026-10-09T19:00:00+00:00'),
            row('new','2026-10-09T19:00:00+00:00','2026-10-09T20:00:00+00:00')])
        self.assertEqual(['new'],[r['successor_candidate_id'] for r in select(model,dict(updated_at=cutoff,rows=[]))])

    def test_duplicate_identity_rejected(self):
        r=row('new','2026-10-09T19:00:00+00:00','2026-10-09T20:00:00+00:00')
        with self.assertRaises(ValueError):select(dict(closed_trades=[r,r]),dict(updated_at='2026-10-09T18:00:00+00:00',rows=[]))

    def test_known_cohort_never_reselected(self):
        r=row('known','2026-10-09T19:00:00+00:00','2026-10-09T20:00:00+00:00')
        self.assertEqual([],select(dict(closed_trades=[r]),dict(updated_at='2026-10-09T18:00:00+00:00',rows=[dict(successor_candidate_id='known')])))

if __name__=='__main__':unittest.main()
