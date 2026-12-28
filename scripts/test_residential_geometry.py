import unittest
from shapely.geometry import box,LineString
from residential_geometry import dimension_key,missing,agrees,swing,route,repair,assess

class TestGeo(unittest.TestCase):
    def test_measure(self):
        k=dimension_key((0,0),(1,0))
        self.assertEqual(missing([k,k],[dimension_key((1,0),(0,0))]),[k])
        self.assertFalse(agrees([1],[1,2]))
        self.assertFalse(agrees([1],[float('nan')]))
    def test_mirror(self):
        obs={"柜":box(-3,1,-1,2)}
        self.assertFalse(swing((0,0),5,0,90,obs))
        self.assertEqual(swing((0,0),5,180,-90,obs),["柜"])
    def test_route(self):
        p=[(0,0),(10,0)]
        other={"线":LineString([(5,-1),(5,1)])}
        q,bad=route(p,other,{},box(-1,-5,11,5),1)
        self.assertFalse(bad)
        self.assertEqual(q[::2],p)
        self.assertTrue(route(p,other,{},box(0,0,10,.2),1)[1])
    def test_guard(self):
        base=lambda:{"构件":{"a":False,"b":True}}
        ok=lambda p:(1,{"构件":{"a":True,"b":True}})
        self.assertEqual(repair(base,ok,{("构件","a"):1})[0],1)
        with self.assertRaises(ValueError):
            repair(base,lambda p:(1,{"构件":{"a":True,"b":False}}),{("构件","a"):1})
        self.assertEqual(assess(80,{"功能":{"a":None}})[:2],(80,15))
if __name__=="__main__":
    unittest.main()
