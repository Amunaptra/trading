import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from tools.collect_successor_new_mark_paths import main


class Session:
    def __init__(self,rate_limit=False):self.calls=[];self.rate_limit=rate_limit;self.closed=False
    def mount(self,*args):pass
    def close(self):self.closed=True
    def get(self,url,**kwargs):
        assert url=='https://demo-fapi.binance.com/fapi/v1/markPriceKlines'
        assert kwargs['allow_redirects'] is False
        self.calls.append((url,kwargs));params=kwargs['params']
        data=[[at,'1','1','1','1','0',at+59999] for at in range(params['startTime'],params['endTime']+1,60000)]
        class Response:
            status_code=429 if self.rate_limit else 200
            def json(self):return data
        return Response()


class CollectionTests(unittest.TestCase):
    def run_fixture(self,rate_limit=False):
        cohort=Path(__file__).resolve().parents[1]/'research_lab/reports/successor_new_closures_20261011_v1.json'
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'result.json';session=Session(rate_limit)
            with patch('sys.argv',['collect','--cohort',str(cohort),'--output',str(out)]),patch('tools.collect_successor_new_mark_paths.requests.Session',return_value=session):
                main()
            return session,json.loads(out.read_bytes())

    def test_exact_two_demo_anonymous_reads(self):
        s,r=self.run_fixture();self.assertEqual(r['requests'],2);self.assertTrue(s.closed)
        self.assertEqual(r['signed_requests'],0);self.assertEqual(r['exchange_writes'],0)
        self.assertTrue(all(x['complete_grid'] for x in r['rows']))
        self.assertEqual({x['symbol'] for x in r['rows']},{'AEROUSDT','KAIAUSDT'})

    def test_rate_limit_stops_no_retry(self):
        s,r=self.run_fixture(True);self.assertEqual(len(s.calls),1);self.assertTrue(s.closed)
        self.assertEqual(r['rows'][0]['error'],'RATE_LIMIT_NO_RETRY')

    def test_one_explicit_new_case(self):
        cohort=Path(__file__).resolve().parents[1]/'research_lab/reports/successor_new_closures_20261011_v2.json'
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'result.json';session=Session()
            with patch('sys.argv',['collect','--cohort',str(cohort),'--output',str(out),'--symbols','RLCUSDT']),patch('tools.collect_successor_new_mark_paths.requests.Session',return_value=session):
                main()
            r=json.loads(out.read_bytes())
        self.assertEqual(r['declared_symbols'],['RLCUSDT'])
        self.assertEqual(len(session.calls),1)
        self.assertEqual(r['rows'][0]['symbol'],'RLCUSDT')
        self.assertTrue(r['rows'][0]['complete_grid'])

    def test_duplicate_symbol_refused_without_request(self):
        cohort=Path(__file__).resolve().parents[1]/'research_lab/reports/successor_new_closures_20261011_v1.json'
        with tempfile.TemporaryDirectory() as tmp:
            session=Session()
            with patch('sys.argv',['collect','--cohort',str(cohort),'--output',str(Path(tmp)/'out.json'),'--symbols','AEROUSDT','AEROUSDT']),patch('tools.collect_successor_new_mark_paths.requests.Session',return_value=session):
                with self.assertRaisesRegex(ValueError,'symbol_bound'):main()
        self.assertEqual(session.calls,[])


if __name__=='__main__':unittest.main()
