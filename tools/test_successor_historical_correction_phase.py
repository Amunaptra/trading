import unittest
import json
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tools.analyze_successor_correction_phase import analyze_history,summarize
from tools.analyze_successor_historical_correction_phase import accumulate,format_groups,summarize as annual_summary,sha
from tools.test_successor_correction_phase import bars,after


class AnnualCorrectionTests(unittest.TestCase):
    def test_grouped_accumulator_preserves_full_small_summary(self):
        rows=analyze_history('X',bars()+[after(8,111),after(9,113)])
        g={};p={}
        for r in rows:accumulate(g,p,r)
        result=format_groups(g,p);base=summarize(rows)
        groups=[{k:v for k,v in row.items() if k not in ('scope','label')} for row in result['groups'] if row['scope']=='overall']
        pairs=[{k:v for k,v in row.items() if k not in ('scope','label')} for row in result['paired'] if row['scope']=='overall']
        key=lambda r:(r['side'],r.get('terminal_status',''),r.get('phase',''),r['geometry'])
        self.assertEqual(sorted(groups,key=key),sorted([r for r in base['groups'] if r['seed_denominator']],key=key))
        self.assertEqual(sorted(pairs,key=key),sorted([r for r in base['paired'] if r['side'] in ('all','long')],key=key))

    def test_no_cross_denominator_preserved(self):
        rows=analyze_history('X',bars());g={};p={}
        for r in rows:accumulate(g,p,r)
        for row in format_groups(g,p)['groups']:
            if row['phase']=='CROSS':
                self.assertGreater(row['seed_denominator'],0)
                self.assertEqual(row['phase_available'],0)
                self.assertIsNone(row['ideal_mean_r'])

    def test_partitions_have_same_denominators(self):
        rows=analyze_history('X',bars()+[after(8,89)]);g={};p={}
        for r in rows:accumulate(g,p,r)
        out=format_groups(g,p)['groups']
        cells=[r for r in out if r['side']=='all' and r['terminal_status']=='all' and r['phase']=='CONFIRMATION' and r['geometry']=='COMMON_ORIGIN']
        self.assertEqual({r['seed_denominator'] for r in cells},{len(rows)})

    def test_manifest_hash_and_duplicate_seed(self):
        rows=analyze_history('X',bars())
        with TemporaryDirectory() as tmp, patch('tools.analyze_successor_historical_correction_phase.SYMBOLS',('X',)):
            directory=Path(tmp);path=directory/'X.json'
            def store(records):
                path.write_text(json.dumps(dict(symbol='X',rows=records,archive_proof=[],input_bars=8)))
                (directory/'manifest.json').write_text(json.dumps(dict(errors=[],results=[dict(symbol='X',seeds=len(records),sha256=sha(path))])))
            store(rows);self.assertEqual(annual_summary(directory)['seeds'],len(rows))
            path.write_text('{}')
            with self.assertRaises(ValueError):annual_summary(directory)
            store(rows+rows)
            with self.assertRaises(ValueError):annual_summary(directory)

    def test_month_boundary_keeps_same_seed_and_confirmation_cohort(self):
        seq=bars()+[after(8,111)]
        end=int(datetime(2025,2,1,tzinfo=timezone.utc).timestamp()*1000)-1
        offset=end-seq[7]['close_time']
        for b in seq:
            for k in ('open_time','close_time','received_at_ms'):b[k]+=offset
        rows=analyze_history('X',seq);long=[r for r in rows if r['seed']['side']=='long'][0]
        self.assertEqual(long['terminal_status'],'CROSSED')
        self.assertEqual({p['event_id'] for p in long['phases']},{long['seed']['identity']})
        groups={};pairs={};accumulate(groups,pairs,long)
        months=[g for g in format_groups(groups,pairs)['groups'] if g['scope']=='month']
        self.assertEqual({g['label'] for g in months},{'2025-01'})
        self.assertTrue(all(g['phase_available']==1 for g in months))


if __name__=='__main__':unittest.main()
