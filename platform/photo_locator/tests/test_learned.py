import unittest
import numpy as np
from learned import geometric_support, select_location


def candidate(scan, x=0, z=0, inliers=40):
    return {'reference':dict(scan_id=scan,display_id=scan,face='f',x=x,y=0,z=z),
            'inliers':inliers,'ratio':.6,'spread':True}


class GeometryTests(unittest.TestCase):
    def test_spatially_distributed_correspondences(self):
        a=np.float32([(x,y) for x in (80,180,280,380,480) for y in (80,180,280,380,480)])
        b=a*.7+20
        score,ratio,spread=geometric_support(a,b,(600,800))
        self.assertEqual(score,25)
        self.assertTrue(spread)
        self.assertGreater(ratio,.9)

    def test_repeated_linear_features_are_not_a_location(self):
        a=np.float32([(x,200) for x in range(20,500,10)])
        _,_,spread=geometric_support(a,a+10,(600,800))
        self.assertFalse(spread)

    def test_ambiguous_other_floor_is_rejected(self):
        result=select_location([candidate('one'),candidate('two',z=3,inliers=35)],'gcu')
        self.assertFalse(result['success'])

    def test_ambiguous_other_room_is_rejected(self):
        result=select_location([candidate('one'),candidate('two',x=20,inliers=35)],'gcu')
        self.assertFalse(result['success'])

    def test_adjacent_views_keep_best_scan_and_coordinates(self):
        result=select_location([candidate('one',x=1),candidate('two',x=2,inliers=30)],'gcu')
        self.assertTrue(result['success'])
        self.assertEqual((result['scan_id'],result['x'],result['building']),('one',1,'gcu'))
        self.assertTrue(result['estimated'])

    def test_no_verified_matches_do_not_guess(self):
        self.assertFalse(select_location([],'gcu')['success'])
        weak=candidate('one');weak['spread']=False
        self.assertFalse(select_location([weak],'gcu')['success'])


if __name__=='__main__': unittest.main()
