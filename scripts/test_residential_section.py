import unittest
import ezdxf
from residential_section import texture,turn,detail_index,reconcile

class TestSection(unittest.TestCase):
    def setUp(self):
        self.m=ezdxf.new().modelspace()

    def test_materials(self):
        for i,k in enumerate(("保温","砂浆","砌体","混凝土","土")):
            h=texture(self.m,(200*i,0),150,600,k,15)
            self.assertTrue(h.paths[0].is_closed)
        with self.assertRaises(ValueError):
            texture(self.m,(0,0),0,20,"土",10)
        self.assertFalse(self.m.doc.audit().errors)

    def test_return(self):
        for a in (-1,1):
            for b in (-1,1):
                p=turn(self.m,(0,0),(60*a,0),(60*a,40*b),8)
                self.assertAlmostEqual(p[1][4],a*b*(2**.5-1))
                self.assertEqual(tuple(p[2][:2]),(60*a,8*b))
        with self.assertRaises(ValueError):
            turn(self.m,(0,0),(1,0),(1,8),2)

    def test_index(self):
        detail_index(self.m,(20,10),1,"02",20)
        self.assertEqual([t.dxf.text for t in self.m.query("TEXT")],["1","02"])
        self.assertEqual(reconcile([1,2],[2]),{1})
        for t,r in [([1,1],[1]),([1],[2])]:
            with self.assertRaises(ValueError):
                reconcile(t,r)

if __name__=="__main__":
    unittest.main()
