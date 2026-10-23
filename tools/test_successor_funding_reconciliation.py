import copy
from unittest import TestCase
from tools.reconcile_successor_funding import reconcile,owner_interval


class FundingReconciliationTests(TestCase):
    def owner(self,candidate='one',symbol='ETHUSDT',start=10,end=50,state='CLOSED'):
        return dict(candidate_id=candidate,symbol=symbol,start_ms=start,end_ms=end,state=state)

    def income(self,stamp=20,value='-0.1',transaction=1):
        return dict(symbol='ETHUSDT',time=stamp,income=value,tranId=transaction,asset='USDT',incomeType='FUNDING_FEE')

    def run_reconciliation(self,owners=None,incomes=None,**kwargs):
        return reconcile(owners if owners is not None else [self.owner()],
            incomes if incomes is not None else [self.income()],start_ms=1,end_ms=100,complete=True,**kwargs)

    def test_debit_fee_sign(self):
        r=self.run_reconciliation()['owners'][0]
        self.assertEqual(r['funding_cash_flow_usdt'],'-0.1');self.assertEqual(r['funding_fee_usdt'],'0.1')

    def test_credit_sign(self):
        r=self.run_reconciliation(incomes=[self.income(value='0.2')])['owners'][0]
        self.assertEqual(r['funding_cash_flow_usdt'],'0.2');self.assertEqual(r['funding_fee_usdt'],'-0.2')

    def test_large_exchange_identity_is_lossless_text(self):
        identity=1608491305275721250
        r=self.run_reconciliation(incomes=[self.income(transaction=identity)])
        self.assertEqual(r['owners'][0]['transactions'][0]['tran_id'],str(identity))

    def test_complete_empty_closed_is_zero(self):
        r=self.run_reconciliation(incomes=[])['owners'][0]
        self.assertEqual(r['status'],'CLOSED_RECONCILED');self.assertEqual(r['funding_cash_flow_usdt'],'0')

    def test_open_accrual_is_not_final_settlement(self):
        r=self.run_reconciliation(owners=[self.owner(state='FILLED')])['owners'][0]
        self.assertEqual(r['status'],'OPEN_ACCRUAL_ONLY')

    def test_overlap_never_allocates_or_reports_zero(self):
        r=self.run_reconciliation(owners=[self.owner(),self.owner('two')])
        self.assertEqual(len(r['unallocated_income']),1)
        self.assertTrue(all(x['status']=='AMBIGUOUS' and x['funding_cash_flow_usdt'] is None for x in r['owners']))

    def test_shared_close_open_instant_is_ambiguous(self):
        r=self.run_reconciliation(owners=[self.owner(end=20),self.owner('two',start=20)],incomes=[self.income()])
        self.assertEqual(r['unallocated_income'][0]['reason'],'AMBIGUOUS_OWNER')

    def test_duplicate_transaction_is_idempotent(self):
        event=self.income();r=self.run_reconciliation(incomes=[event,event])
        self.assertEqual(r['duplicate_rows'],1);self.assertEqual(r['owners'][0]['funding_fee_usdt'],'0.1')

    def test_conflicting_duplicate_rejected(self):
        with self.assertRaises(ValueError):self.run_reconciliation(incomes=[self.income(),self.income(value='2')])

    def test_incomplete_query_cannot_be_zero_or_settled(self):
        r=reconcile([self.owner()],[],start_ms=1,end_ms=100,complete=False)['owners'][0]
        self.assertEqual(r['status'],'INCOMPLETE_QUERY');self.assertIsNone(r['funding_cash_flow_usdt'])

    def test_window_does_not_cover_trade(self):
        r=reconcile([self.owner(start=1)],[],start_ms=2,end_ms=100,complete=True)['owners'][0]
        self.assertEqual(r['status'],'INCOMPLETE_QUERY')

    def test_invalid_owner_blocks_same_symbol_only(self):
        r=self.run_reconciliation(owners=[self.owner(),self.owner('two','SOLUSDT')],blocked_symbols={'ETHUSDT'})
        self.assertIsNone(r['owners'][0]['funding_cash_flow_usdt']);self.assertEqual(r['owners'][1]['status'],'CLOSED_RECONCILED')

    def test_unknown_income_is_retained(self):
        event=dict(self.income(),symbol='UNKNOWNUSDT');r=self.run_reconciliation(incomes=[event])
        self.assertEqual(r['unallocated_income'][0]['reason'],'NO_KNOWN_OWNER')

    def test_wrong_asset_time_type_and_nan_rejected(self):
        for event in (dict(self.income(),asset='BTC'),dict(self.income(),time=200),dict(self.income(),income='NaN'),dict(self.income(),incomeType='COMMISSION')):
            with self.subTest(event=event),self.assertRaises(ValueError):self.run_reconciliation(incomes=[event])

    def test_owner_quantity_and_identity(self):
        p=dict(entry_order=dict(symbol='ETHUSDT',orderId=1,executedQty='2',time=10,side='BUY'),
            intent=dict(symbol='ETHUSDT',entry_order_id=1,side='long'),
            exit_order=dict(symbol='ETHUSDT',orderId=2,side='SELL',status='FILLED',reduceOnly=True,executedQty='2',updateTime=50))
        row=dict(candidate='one',symbol='ETHUSDT',state='CLOSED',payload=p)
        self.assertEqual(owner_interval(row,100)['end_ms'],50)
        bad=copy.deepcopy(row);bad['payload']['exit_order']['executedQty']='1'
        with self.assertRaises(ValueError):owner_interval(bad,100)
        bad=copy.deepcopy(row);bad['payload']['intent']['entry_order_id']=2
        with self.assertRaises(ValueError):owner_interval(bad,100)
        bad=copy.deepcopy(row);bad['payload']['exit_order']['side']='BUY'
        with self.assertRaises(ValueError):owner_interval(bad,100)
        bad=copy.deepcopy(row);bad['payload']['entry_order']['orderId']=None
        bad['payload']['intent']['entry_order_id']=None
        with self.assertRaises(ValueError):owner_interval(bad,100)
