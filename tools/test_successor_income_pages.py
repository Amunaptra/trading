import unittest
from tools.successor_income_pages import query_income


class IncomePagesTests(unittest.TestCase):
    def rows(self, count, offset=0):
        return [dict(tranId=1608491304436861060+offset+i, time=20,
            symbol='ETHUSDT', incomeType='FUNDING_FEE', asset='USDT', income='0.1')
            for i in range(count)]

    def run_pages(self, pages, **kwargs):
        calls = []
        def get(path, params):
            calls.append((path, params))
            return pages[len(calls)-1]
        result = query_income(get, start_ms=10, end_ms=30, **kwargs)
        return result, calls

    def test_empty_is_complete(self):
        (rows, proof), calls = self.run_pages([dict(ok=True, data=[])])
        self.assertEqual(rows, [])
        self.assertTrue(proof['query_complete'])
        self.assertEqual(len(calls), 1)

    def test_short_first_page_and_lossless_id(self):
        (rows, proof), calls = self.run_pages([dict(ok=True, data=self.rows(20))])
        self.assertEqual(rows[0]['tranId'], 1608491304436861060)
        self.assertEqual(proof['rows_read'], 20)
        self.assertEqual(calls[0][0], '/fapi/v1/income')

    def test_full_then_short_fixed_window(self):
        (rows, proof), calls = self.run_pages([dict(ok=True, data=self.rows(1000)),
            dict(ok=True, data=self.rows(3, 1000))])
        self.assertEqual(len(rows), 1003)
        self.assertEqual(proof['pages_read'], 2)
        self.assertEqual(proof['request_weight_upper_bound'], 60)
        self.assertEqual([p['page'] for _, p in calls], [1, 2])
        self.assertTrue(all(p['startTime']==10 and p['endTime']==30 for _, p in calls))

    def test_exact_multiple_requires_empty_tail(self):
        (rows, proof), _ = self.run_pages([dict(ok=True, data=self.rows(1000)),
            dict(ok=True, data=[])])
        self.assertEqual(len(rows), 1000)
        self.assertEqual(proof['pages_read'], 2)

    def test_full_last_page_is_not_complete(self):
        with self.assertRaisesRegex(ValueError, 'cap_incomplete'):
            self.run_pages([dict(ok=True, data=self.rows(1000))], max_pages=1)

    def test_failed_second_page_discards_partial_result(self):
        with self.assertRaisesRegex(ValueError, 'page_unavailable'):
            self.run_pages([dict(ok=True, data=self.rows(1000)), dict(ok=False)])

    def test_repeated_page_and_overlapping_tail_rejected(self):
        for tail in (self.rows(1000), self.rows(1, 999)):
            with self.subTest(size=len(tail)), self.assertRaisesRegex(ValueError, 'overlap'):
                self.run_pages([dict(ok=True, data=self.rows(1000)), dict(ok=True, data=tail)])

    def test_malformed_event_rejected(self):
        for patch in (dict(tranId=True), dict(time=31), dict(asset='BTC'),
                      dict(incomeType='COMMISSION')):
            event=dict(self.rows(1)[0], **patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.run_pages([dict(ok=True, data=[event])])

    def test_deadline_after_read_rejects_late_success(self):
        ticks=iter([0, 0, 12])
        with self.assertRaisesRegex(ValueError, 'budget_exhausted'):
            self.run_pages([dict(ok=True, data=[])], clock=lambda:next(ticks))

    def test_invalid_bounds_do_not_request(self):
        for options in (dict(max_pages=0), dict(max_pages=17),
                        dict(budget_seconds=float('nan')), dict(budget_seconds=True)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                query_income(lambda *_: self.fail('must not request'), start_ms=10,
                             end_ms=30, **options)


if __name__ == '__main__':
    unittest.main()
