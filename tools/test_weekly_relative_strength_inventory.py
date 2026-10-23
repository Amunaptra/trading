"""Synthetic tests of the exact inventory SQL; no lake or exchange access."""
import ast
from pathlib import Path
import unittest
import duckdb

SOURCE=Path(__file__).with_name('inventory_weekly_relative_strength_inputs.py')
parent=ast.parse(globals().get('INVENTORY_SOURCE_TEXT') or SOURCE.read_text(encoding='utf-8'))
child=next(n.value.value for n in parent.body if isinstance(n,ast.Assign)
           and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
SQL=next(n.value for n in ast.walk(ast.parse(child)) if isinstance(n,ast.Constant)
         and isinstance(n.value,str) and n.value.startswith('WITH bucketed'))
HOUR=3600000
WEEK=345600000+20*604800000


class FormationCoverageTests(unittest.TestCase):
    def setUp(self):
        self.db=duckdb.connect(':memory:')
        self.db.execute('CREATE TABLE hourly_observed(symbol VARCHAR,open_time BIGINT,close_time BIGINT,close DOUBLE,quote_volume DOUBLE)')

    def tearDown(self):
        self.db.close()

    def rows(self,start=-1):
        return [('BTCUSDT',WEEK+i*HOUR,WEEK+(i+1)*HOUR-1,100.0,10.0) for i in range(start,168)]

    def query(self,rows):
        self.db.executemany('INSERT INTO hourly_observed VALUES (?,?,?,?,?)',rows)
        return self.db.execute(SQL).fetchall()

    def test_169_closes_required(self):
        self.assertEqual(self.query(self.rows()),[(WEEK,1)])

    def test_168_closes_without_boundary_rejected(self):
        self.assertEqual(self.query(self.rows(0)),[])

    def test_missing_internal_hour_rejected(self):
        rows=self.rows();del rows[50]
        self.assertEqual(self.query(rows),[])

    def test_duplicate_internal_hour_rejected(self):
        rows=self.rows();rows.append(rows[50])
        self.assertEqual(self.query(rows),[])

    def test_invalid_close_rejected(self):
        rows=self.rows();row=list(rows[50]);row[3]=None;rows[50]=tuple(row)
        self.assertEqual(self.query(rows),[])

    def test_zero_week_volume_rejected(self):
        self.assertEqual(self.query([(*r[:4],0.0) for r in self.rows()]),[])

    def test_bad_close_boundary_rejected(self):
        rows=self.rows();row=list(rows[50]);row[2]+=1;rows[50]=tuple(row)
        self.assertEqual(self.query(rows),[])


if __name__=='__main__':unittest.main()
