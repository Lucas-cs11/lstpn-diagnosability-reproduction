import unittest
from fractions import Fraction as F
from support_mass import Leaf,get_caps,risk_bounds
def I(a,b):return F(a),F(b)
def L(path,C,word,support,prefix=None,tail=()):
    return Leaf((path,),C,(word,),support,prefix,tail)
class Controls(unittest.TestCase):
    def test_disjoint(self):
        xs=[L('n',0,'a',I(0,1)),L('f',1,'a',I(2,3))]
        self.assertEqual(get_caps(xs)['upper'],(F(0),F(0)))
    def test_different_word(self):
        xs=[L('n',0,'a',I(0,2)),L('f',1,'b',I(0,2))]
        self.assertEqual(get_caps(xs)['upper'],(F(0),F(0)))
    def test_point_continuous_both(self):
        xs=[L('n',0,'a',I(0,1),I(0,0),(I(0,1),)),L('f',1,'a',I(1,2),I(1,1),(I(0,1),))]
        self.assertEqual(get_caps(xs)['upper'],(F(0),F(0)))
    def test_shared_atom(self):
        xs=[L('n',0,'a',I(1,1),I(1,1),(I(0,0),)),L('f',1,'a',I(1,1),I(1,1),(I(0,0),))]
        self.assertEqual(get_caps(xs)['upper'],(F(1),F(1)))
    def test_atom_vs_continuous(self):
        xs=[L('n',0,'a',I(1,1)),L('f',1,'a',I(1,2),I(1,1),(I(0,1),))]
        u=get_caps(xs)['upper'];self.assertEqual(u,(F(1),F(0)))
        # Pe zero ⇒ Gamma 1 even when one class allocates all mass on a point.
        self.assertEqual(risk_bounds(F(1,2),F(1,2),F(1,4),*u),((F(0),F(0)),(F(1),F(1))))
    def test_positive_width(self):
        xs=[L('n',0,'a',I(0,4),I(0,0),(I(0,4),)),L('f',1,'a',I(3,5),I(3,3),(I(0,2),))]
        self.assertEqual(get_caps(xs)['upper'],(F(1,4),F(1,2)))
    def test_noneligible_leaf_bound(self):
        xs=[L('n',0,'a',I(0,4),I(0,0),(I(0,4),)),L('bad',0,'a',I(3,3)),L('f',1,'a',I(3,5),I(3,3),(I(0,2),))]
        self.assertEqual(get_caps(xs)['upper'],(F(1),F(1,2)))
    def test_common_union(self):
        xs=[L('n',0,'a',I(0,4),I(0,0),(I(0,4),)),L('f1',1,'a',I(1,2)),L('f2',1,'a',I(F(3,2),3))]
        self.assertEqual(get_caps(xs)['upper'],(F(1,2),F(1)))
    def test_duplicate_reject(self):
        x=L('n',0,'a',I(0,4))
        with self.assertRaises(ValueError):get_caps([x,x])
    def test_invalid_prefix(self):
        with self.assertRaises(ValueError):L('n',0,'a',I(0,5),I(0,0),(I(0,1),))
    def test_risk(self):
        self.assertEqual(risk_bounds(F(1,2),F(1,2),F(3,20),F(1,120),F(1,120)),((F(0),F(1,240)),(F(119,120),F(1))))
if __name__=='__main__':unittest.main()
