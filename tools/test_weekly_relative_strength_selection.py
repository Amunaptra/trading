import unittest
from tools.audit_weekly_relative_strength_coverage import select_basket


class SelectionTests(unittest.TestCase):
    def rows(self):return [(f'S{i:02}',100.0,float(i)) for i in range(30)]

    def test_volume_tie_symbol_order_then_score(self):
        state,legs=select_basket(self.rows())
        self.assertEqual(state,'SELECTED')
        self.assertEqual(legs,[(f'S{i:02}','short') for i in range(5)]+[(f'S{i:02}','long') for i in range(20,25)])

    def test_order_invariant(self):
        self.assertEqual(select_basket(self.rows()),select_basket(list(reversed(self.rows()))))

    def test_all_equal_is_not_arbitrary_selection(self):
        self.assertEqual(select_basket([(r[0],r[1],0) for r in self.rows()]),('NO_MEASURABLE_SELECTION',[]))

    def test_fewer_than25_not_reduced_basket(self):
        self.assertEqual(select_basket(self.rows()[:24]),('INSUFFICIENT_FORMATION',[]))

    def test_duplicate_symbol_rejected(self):
        with self.assertRaises(ValueError):select_basket(self.rows()+self.rows()[:1])

    def test_no_future_input_fields(self):
        # Deliberately attach inverted/missing future outcomes: the selector
        # reads only the three formation fields and cannot drop future losers.
        augmented=[(*r, None if i%2 else -1000) for i,r in enumerate(self.rows())]
        self.assertEqual(select_basket(augmented),select_basket(self.rows()))


if __name__=='__main__':unittest.main()
