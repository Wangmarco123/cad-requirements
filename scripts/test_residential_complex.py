import unittest
from residential_complex import compute,objects,steps,fan,footprint,skins,wall_section


def demo():
    a=[[0,0],[8000,0],[8000,4000],[5000,4000],[5000,7000],[0,7000]]
    one=[[0,0],[5000,0],[5000,7000],[0,7000]]
    two=[[5000,0],[8000,0],[8000,4000],[5000,4000]]
    return {"外环":a,"构造":[["饰面",18],["基层",190]],
        "屋面":{"分区":[{"外环":one,"出口":"a","流线":[[2500,3000,80],[2500,0,0]],"最小坡度":0.02},
                        {"外环":two,"出口":"b","流线":[[6000,2500,90],[8000,2500,0]],"最小坡度":0.03}],
               "水落口":{"a":[2500,0,0],"b":[8000,2500,0]}},
        "扇步":[[1500,1500],650,800,400,[0,20,45,65,90],250]}


class Complex(unittest.TestCase):
    def test_shape(self):
        d=demo()
        self.assertEqual(compute(d)["汇水面积"],{"a":35,"b":12})
        self.assertGreater(len(objects(d)),10)
        self.assertEqual(wall_section(d["构造"],800)[1],208)
        p=footprint([[0,0],[9000,0],[7000,6000],[0,6000]],
                    [[[1500,1500],[3000,1500],[3000,3000],[1500,3000]]])
        pieces,q=skins(p,d["构造"])
        self.assertAlmostEqual(sum(s.area for _,s in pieces)+q.area,p.area)
        with self.assertRaises(ValueError):
            skins(p,[["薄颈",1000]])

    def test_drain(self):
        for key,v in [("流线",[[2500,3000,-1],[2500,0,0]]),("最小坡度",0.08),
                      ("出口","b"),("外环",[[0,0],[100,0],[100,100]])]:
            d=demo()
            d["屋面"]["分区"][0][key]=v
            with self.assertRaises(ValueError):
                compute(d)
        d=demo()
        d["屋面"]["分区"].append(d["屋面"]["分区"][1])
        with self.assertRaises(ValueError):
            compute(d)

    def test_runs(self):
        runs=[[[0,0],0,7,290,155,1250],[[3000,0],90,10,290,155,1250]]
        self.assertEqual(steps(0,runs,2635)[6][2],1085)
        with self.assertRaises(ValueError):
            steps(0,runs,2600)
        with self.assertRaises(ValueError):
            fan([0,0],50,900,350,[0,15,40],200)


if __name__=="__main__":
    unittest.main()
