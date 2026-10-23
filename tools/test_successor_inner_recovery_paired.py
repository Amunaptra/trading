import copy
from dataclasses import asdict
import unittest
from tools.test_successor_inner_recovery import fixture
from tools.probe_successor_inner_recovery import seal,advance,FIVE
from tools.analyze_successor_inner_recovery_paths import follow
from tools.analyze_successor_inner_recovery_paired import analyze


def source(extra=(),birth_price=None):
    rows=fixture()
    if birth_price is not None:rows[-1].update(open=birth_price,high=birth_price+.2,low=birth_price-.2,close=birth_price)
    for r in rows:r['received_at_ms']=r['close_time']+100
    event=seal('TESTUSDT','long',rows,as_of_ms=rows[-1]['received_at_ms'])['event']
    birth=dict(kind='EVENT_BIRTH',event=asdict(event),observed_at=rows[-1]['received_at_ms'],symbol='TESTUSDT')
    records=[birth]
    for raw in extra:
        at=rows[-1]['close_time']+1
        r=dict(open_time=at,close_time=at+FIVE-1,open=raw[0],high=raw[1],low=raw[2],close=raw[3],received_at_ms=at+FIVE+99)
        rows.append(r);old=event;event=advance(event,r,as_of_ms=r['received_at_ms'])
        if old.phase!=event.phase:records.append(dict(kind='EVENT_PHASE',event=asdict(event),observed_at=r['received_at_ms']))
    end='CENSORED_PENDING_AT_ARCHIVE_END' if event.phase=='PENDING_INNER_RECOVERY' else event.phase
    item=dict(event_id=event.event_id,birth=birth,latest=asdict(event),end_state=end)
    wait=[]
    if event.trigger_at is not None:
        i=next(i for i,r in enumerate(rows) if r['close_time']==event.trigger_at);raw=rows[i]
        path=follow('long',raw['close'],event.stop,event.target,event.trigger_at,raw['received_at_ms'],rows[i+1:])
        wait=[dict(event_id=event.event_id,path=path,original_knowledge_cutoff=raw['received_at_ms'],trigger_close=event.trigger_at)]
    return dict(births=1,events=[item],records=records),dict(histories={'TESTUSDT':rows}),dict(rows=wait)


class PairedTests(unittest.TestCase):
    def test_absolute_stop_target_preserved_not_r(self):
        a,b,c=source([(105,105.2,104.8,105),(108,108.2,107.8,108),(109,109.2,108.8,109),(109,110.4,108.5,110)])
        r=analyze(a,b,c)['rows'][0]
        early,late=r['confirmation']['path'],r['inner_reclaim']['path']
        self.assertEqual((early['stop'],early['target']),(late['stop'],late['target']))
        self.assertNotEqual(early['reference'],late['reference']);self.assertNotEqual(early['gross_target_r'],late['gross_target_r'])

    def test_never_crossing_not_removed_policy_pending_unknown(self):
        a,b,c=source([(105,105.2,104.8,105)])
        result=analyze(a,b,c);self.assertEqual(1,len(result['rows']))
        self.assertEqual('POLICY_CENSORED',result['rows'][0]['inner_reclaim']['status'])
        self.assertIsNone(result['rows'][0]['inner_reclaim']['stress_policy_fraction'])

    def test_no_entry_zero_is_not_open_trade_unknown(self):
        a,b,c=source([(105,105.2,104.8,105),(103,104,101,101.5)])
        r=analyze(a,b,c)['rows'][0]
        self.assertEqual('NO_ENTRY',r['inner_reclaim']['status']);self.assertEqual('0',r['inner_reclaim']['stress_policy_fraction'])
        self.assertEqual('STOP_FIRST',r['confirmation']['path']['state'])

    def test_prior_target_not_resurrected_and_past_cross_not_backdated(self):
        for price,status in ((111,'NO_ENTRY'),(108,'REFERENCE_ENTRY_NOT_AUTHENTICATED_FILL')):
            a,b,c=source(birth_price=price);r=analyze(a,b,c)['rows'][0]
            self.assertEqual(status,r['confirmation']['status']);self.assertEqual('NO_ENTRY',r['inner_reclaim']['status'])
            if price==108:self.assertEqual(a['events'][0]['birth']['observed_at'],r['confirmation']['knowledge_cutoff'])

    def test_future_outcome_cannot_select_confirmation(self):
        a,b,c=source([(105,105.2,104.8,105)]);one=analyze(a,b,c)['rows'][0]['confirmation']
        altered=copy.deepcopy(a);altered['events'][0]['end_state']='PRE_TRIGGER_STOP_INVALIDATED'
        two=analyze(altered,b,c)['rows'][0]['confirmation']
        self.assertEqual(one,two)

    def test_duplicate_or_missing_wait_population_rejected(self):
        a,b,c=source();a['events'].append(copy.deepcopy(a['events'][0]));a['births']=2
        with self.assertRaises(ValueError):analyze(a,b,c)
        a,b,c=source([(108,108.2,107.8,108)])
        with self.assertRaises(ValueError):analyze(a,b,dict(rows=[]))


if __name__=='__main__':unittest.main()
