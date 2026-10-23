import unittest
from tools.analyze_successor_source_routes import analyze_roles,ROUTES,actual_roles

class SourceRoleTests(unittest.TestCase):
    def row(self,route,state,value):
        return dict(route=route,structural=state,market='NO_JOIN_OBSERVED',side='short',close_time=299999,
                    versions={},path=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',signed_fraction=value))
    def test_different_routes_not_cross_matched(self):
        rows=[self.row(ROUTES[0],'ENTRY_WINDOW_OBSERVED','-.1'),self.row(ROUTES[1],'WAIT_GEOMETRY','.1')]
        _,pairs=analyze_roles(rows);self.assertTrue(all(not p['cells'] for p in pairs))
    def test_same_role_is_paired(self):
        rows=[self.row(ROUTES[0],'ENTRY_WINDOW_OBSERVED','-.1'),self.row(ROUTES[0],'WAIT_GEOMETRY','.1')]
        _,pairs=analyze_roles(rows);self.assertEqual(pairs[0]['splits'][0]['mean_difference'],'-0.2')
    def test_unknown_in_same_role_cell_preserved(self):
        rows=[self.row(ROUTES[0],'ENTRY_WINDOW_OBSERVED','-.1'),self.row(ROUTES[0],'WAIT_GEOMETRY','.1')]
        rows[1]['path']={'quality':'UNKNOWN','reason':'gap'}
        groups,pairs=analyze_roles(rows);self.assertFalse(pairs[0]['cells'])
        self.assertEqual(next(g for g in groups if g['route']==ROUTES[0] and g['field']=='structural' and g['side']=='short' and g['state']=='WAIT_GEOMETRY')['unknown'],1)
    def test_actual_wrong_source_not_relabelled(self):
        with self.assertRaises(ValueError):actual_roles({'patterns':[dict(candidate_id='x',result={'route':ROUTES[0]})]},[dict(candidate='x',pattern={'route':ROUTES[1]})])

if __name__=='__main__':unittest.main()
