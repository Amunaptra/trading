import unittest
from tools.audit_successor_context_archetypes import classify,analyze


class ArchetypeTests(unittest.TestCase):
    def test_directional_symmetry(self):
        self.assertEqual(classify('long',dict(dmi14_1h=1,dmi14_4h=-1)),'ALIGNED/OPPOSED')
        self.assertEqual(classify('short',dict(dmi14_1h=-1,dmi14_4h=1)),'ALIGNED/OPPOSED')

    def test_neutral_and_invalid(self):
        self.assertEqual(classify('long',dict(dmi14_1h=0,dmi14_4h=0)),'NEUTRAL/NEUTRAL')
        with self.assertRaisesRegex(ValueError,'dmi_invalid'):classify('long',dict(dmi14_1h=float('nan'),dmi14_4h=1))

    def test_outcome_does_not_change_archetype(self):
        row=dict(candidate='c',symbol='X',side='long',outcome='stop',net='-1',pattern=dict(
            decision_time=1,signal_close_time=2,as_of_ms=3,route='CLOSED_5M_BREAKOUT',
            regime_context=dict(dmi14_1h=1,dmi14_4h=1)))
        a=analyze(dict(rows=[row]));row.update(outcome='tp1',net='2');b=analyze(dict(rows=[row]))
        self.assertEqual(a['rows'][0]['context_archetype'],b['rows'][0]['context_archetype'])
        row['pattern']['as_of_ms']=1
        self.assertEqual(len(analyze(dict(rows=[row]))['unavailable']),1)


if __name__=='__main__':unittest.main()
