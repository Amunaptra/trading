"""Reuse the existing controlled fill/SL/TP/exit test in its own evidence file."""
from tools import test_successor_br_protection_demo as probe

probe.REPORT=probe.ROOT/'research_lab/reports/successor_quote_fix_controlled_demo_20261005.json'
if __name__=='__main__':probe.main()
