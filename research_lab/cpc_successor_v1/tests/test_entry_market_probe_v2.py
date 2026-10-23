import asyncio
import json
from pathlib import Path
import socket
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from research_lab.cpc_successor_v1 import run_entry_market_probe_v2 as runner
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs


class SocketFixture:
    def __init__(self,payload=None,error=None):self.payload=payload;self.error=error
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
    async def send(self,message):self.sent=json.loads(message)
    async def recv(self):
        if self.error:raise self.error
        if not hasattr(self,'acked'):
            self.acked=True
            return json.dumps({'id':1,'result':None})
        payload=self.payload.pop(0) if isinstance(self.payload,list) else self.payload
        if isinstance(payload,Exception):raise payload
        return json.dumps(payload)


class LiveProbeBoundaryTests(unittest.TestCase):
    def test_real_boundary_path_with_injected_transport_reads_no_orders(self):
        args=inputs();short=inputs('short')
        latest=args['receipts'][-1]
        event={'stream':'aaausdt@kline_5m','data':{'e':'kline','s':'AAAUSDT',
            'E':latest['event_time_ms'],'k':{'s':'AAAUSDT','i':'5m','x':True,
            't':latest['open_time'],'T':latest['close_time'],
            'o':latest['open'],'h':latest['high'],'l':latest['low'],'c':latest['close']}}}
        gateway=MagicMock()
        connect=MagicMock(return_value=SocketFixture(event))
        gateway.capture_execution_commission.return_value=args['commission']
        report={'request_counts':{'public_ws_connections':0,'public_klines_get_attempts':0,
            'demo_commission_read_calls':0,'public_depth_get_attempts':0},'ws_frames_received':0}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel,obj in (('execution_layer_v4/config/settings.json',{}),
                ('research_lab/config/cpc_successor_entry_window_v2.json',args['policy'])):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj))
            with patch.object(runner,'_now',return_value=args['as_of_ms']), \
                 patch.object(runner,'_context',return_value=(
                    {'long':args['structure'],'short':short['structure']},
                    {'long':args['barriers'],'short':short['barriers']})), \
                 patch.object(runner,'_bootstrap',return_value=args['receipts'][:-1]), \
                 patch.object(runner,'build_cpc_v4_gateway',return_value=gateway), \
                 patch.object(runner,'_public_depth',return_value=(args['quote'],args['depth'])):
                result=asyncio.run(runner.collect_one_close(root,'AAAUSDT',1,1000,report,connect_factory=connect))
            self.assertEqual(result['status'],'SOURCE_AND_MARKET_CAPTURED',result)
            self.assertEqual(result['joins']['long']['status'],'ENTRY_MARKET_WINDOW_OBSERVED')
            self.assertEqual(result['joins']['short']['status'],'WAIT_BREAKOUT')
            self.assertIn('/market/stream',connect.call_args.args[0])
            self.assertEqual([m[0] for m in gateway.method_calls],['capture_execution_commission'])
            self.assertEqual(report['request_counts']['public_depth_get_attempts'],1)
            self.assertEqual(report['request_counts']['demo_commission_read_calls'],1)

    def test_no_frames_fails_without_fee_or_depth_reads(self):
        args=inputs();report={'request_counts':{'public_ws_connections':0},'ws_frames_received':0}
        with patch.object(runner,'_now',return_value=args['as_of_ms']), \
             patch.object(runner,'_context',return_value=({},{})), \
             patch.object(runner,'_bootstrap',return_value=[]), \
             patch.object(runner,'build_cpc_v4_gateway') as gateway, \
             patch.object(runner,'_public_depth') as book:
            with self.assertRaisesRegex(ValueError,'no_frames_10s'):
                asyncio.run(runner.collect_one_close(Path('.'),'AAAUSDT',1,1000,report,
                    connect_factory=MagicMock(return_value=SocketFixture(error=asyncio.TimeoutError()))))
            gateway.assert_not_called();book.assert_not_called()

    def test_network_diagnostic_is_classified_not_raw_url_or_secret(self):
        counts={'public_klines_get_attempts':0}
        with patch.object(runner,'_now',return_value=3900000), \
             patch('urllib.request.urlopen',side_effect=urllib.error.URLError(socket.gaierror(-3,'secret-url'))):
            with self.assertRaisesRegex(ValueError,'public_rest_bootstrap_gaierror') as ctx:
                runner._bootstrap('AAAUSDT',3599999,counts)
        self.assertNotIn('secret',str(ctx.exception))
        self.assertEqual(counts['public_klines_get_attempts'],1)

    def test_sparse_intrabar_gap_does_not_replace_closed_bar_freshness(self):
        # Exercise the timeout branch after one valid forming-candle update;
        # a later closed event still must meet receipt/close-age validation.
        args=inputs();r=args['receipts'][-1]
        data={'e':'kline','s':'AAAUSDT','E':r['event_time_ms'],'k':{'s':'AAAUSDT','i':'5m',
            'x':False,'t':r['open_time'],'T':r['close_time'],
            'o':r['open'],'h':r['high'],'l':r['low'],'c':r['close']}}
        closed=json.loads(json.dumps(data));closed['k']['x']=True
        transport=SocketFixture([data,asyncio.TimeoutError(),closed])
        gateway=MagicMock();gateway.capture_execution_commission.return_value=args['commission']
        report={'request_counts':{'public_ws_connections':0,'public_depth_get_attempts':0,
            'demo_commission_read_calls':0},'ws_frames_received':0}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel,obj in (('execution_layer_v4/config/settings.json',{}),
                ('research_lab/config/cpc_successor_entry_window_v2.json',args['policy'])):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj))
            with patch.object(runner,'_now',return_value=args['as_of_ms']), \
                 patch.object(runner,'_context',return_value=({'long':args['structure']},{'long':args['barriers']})), \
                 patch.object(runner,'_bootstrap',return_value=args['receipts'][:-1]), \
                 patch.object(runner,'build_cpc_v4_gateway',return_value=gateway), \
                 patch.object(runner,'_public_depth',return_value=(args['quote'],args['depth'])):
                result=asyncio.run(runner.collect_one_close(root,'AAAUSDT',1,1000,report,
                    connect_factory=MagicMock(return_value=transport)))
        self.assertEqual(result['status'],'SOURCE_AND_MARKET_CAPTURED')
        self.assertEqual(result['idle_intervals'],1)
