import unittest,tempfile
from residential_proof import *
from shapely.geometry import box

class Proof(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(reconcile_counts({1:["a"],2:["b"]},{1:{"b":1},2:{"a":1}}),
                         {(1,"a"):1,(1,"b"):-1,(2,"b"):1,(2,"a"):-1})
        self.assertEqual(reconcile_counts({},{"roof":{"w":2}}),{("roof","w"):-2})
        self.assertFalse(reconcile_counts({1:["x","x"]},{1:{"x":2}}))

    def test_coverage(self):
        w = dict(a=1,b=1,c=1,d=1)
        self.assertEqual(coverage(w,dict(a=(True,"p1"),b=(False,"p2"),c=(True," "))),
                         (25,["c","d"],["b"]))
        with self.assertRaises(ValueError):
            coverage(w,dict(x=(True,"p1")))

    def test_paths(self):
        for top,ok in [(9.9,False),(6,True)]:
            r=paths(box(0,0,10,10),[box(4,0,6,top)],(2,2),{"A":(8,2)},1,.5)
            self.assertEqual(bool(r["A"]),ok)
    def test_headroom(self):
        w=[("a",box(0,0,2,2),1),("b",box(8,0,10,2),1)]
        r=headroom(w,[("斜板",box(0,0,4,3),(0,-1,7)),("梁",box(1,1,2,2),(0,0,4))])
        self.assertEqual(r,{"a":(3,"梁"),"b":None})
    def test_opening(self):
        r={"a":(0,0,2,3),"b":(0,0,2,3)}
        a=openings(r,{"a":(1,0,3,3)})
        self.assertFalse(a["a"][0])
        self.assertIsNone(a["b"])
    def test_network(self):
        p=(0,0,2);q=(0,0,0)
        src={"a":("雨",p)}
        for x,status in [([], "断点"),([("污",p,q)],"断点"),([("雨",p,q)],"到达边界"),([("雨",p,p)],"倒坡或平段")]:
            self.assertEqual(drainage(src,x,{("雨",q)})["a"],status)
    def test_binding(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a"
            p.write_bytes(b"draft")
            digest=fingerprint(p)
            p.write_bytes(b"new")
            with self.assertRaises(ValueError):
                independent(p,digest,lambda p:p,str)
if __name__=="__main__":
    unittest.main()
