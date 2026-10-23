"""Existing protected Demo E2E over the new full quote reader; separate QA cohort."""
from tools import test_successor_br_protection_demo as probe

probe.REPORT=probe.ROOT/'research_lab/reports/successor_quote_shards_controlled_demo_20261006.json'

if __name__=='__main__':
    probe.main()
