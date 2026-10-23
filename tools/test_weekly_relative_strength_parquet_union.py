"""Exercise actual bulk-reader options with heterogeneous physical schemas."""
import ast
from pathlib import Path
import tempfile
import unittest
import duckdb

NAMES=['inventory_weekly_relative_strength_inputs.py','audit_weekly_relative_strength_coverage.py',
       'reconcile_weekly_relative_strength_raw_points.py']


class ParquetSchemaTests(unittest.TestCase):
    def test_all_research_readers_preserve_fractional_quantities(self):
        with tempfile.TemporaryDirectory(prefix='weekly_schema_test_') as folder:
            db=duckdb.connect(':memory:')
            try:
                paths=[str(Path(folder)/'a.parquet'),str(Path(folder)/'b.parquet')]
                db.execute('COPY (SELECT 1::BIGINT AS volume,1::BIGINT AS taker_buy_base) TO ?', [paths[0]])
                db.execute('COPY (SELECT 1.75::DOUBLE AS volume,1.25::DOUBLE AS taker_buy_base) TO ?', [paths[1]])
                for name in NAMES:
                    with self.subTest(reader=name):
                        text=globals().get('TEST_SOURCE_OVERRIDES',{}).get(name)
                        if text is None:text=Path(__file__).with_name(name).read_text()
                        tree=ast.parse(text)
                        child=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
                        calls=[n for n in ast.walk(ast.parse(child)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='from_parquet']
                        self.assertTrue(calls)
                        for call in calls:
                            options={kw.arg:ast.literal_eval(kw.value) for kw in call.keywords}
                            self.assertIs(options.get('union_by_name'),True)
                            values=db.from_parquet(paths,**options).fetchall()
                            self.assertIn((1.75,1.25),values)
            finally:db.close()


if __name__=='__main__':unittest.main()
