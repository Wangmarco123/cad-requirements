import copy
import hashlib
import math
import tempfile
import unittest
from pathlib import Path
from geartrain import audit, verify, TOPICS


def sample():
    g = dict(mn=2, alpha=20, beta=0, z=[20,60], x=[0,0], width=[25,22],
             span=[3,7], center=80, share=1, factor=1,
             contact=[100,[300,310],[900,900]], root=[100,[60,70],[250,250]])
    s = dict(geometry=[150,[70,80],40,1,2,48,45,52], keyway=[12,5,70,0,50], d=40, M=100, key=[12,4,50,100,150], bearing=[20,2,3],
             fatigue=[30,150,20,100,1.5], allow=120)
    return dict(F=600, v=math.pi/3, D=200, motor=2, rpm=900, hours=3000,
                speedTolerance=.01, externalRatio=1, modules=[2], layout="高速分流",
                eta=[.98,.96,.96,.99], stages=[[dict(copy.deepcopy(g),share=.5,factor=1.1)
                for _ in range(2)],[g]], shafts=[[copy.deepcopy(s)] for _ in range(3)])


class GearTests(unittest.TestCase):
    def test_values(self):
        r = audit(sample())
        self.assertAlmostEqual(r["speed"],math.pi/3)
        self.assertEqual(r["ratio"],9)
        self.assertEqual(r["stages"][0][0]["gears"][0]["df"],35)
        self.assertAlmostEqual(r["shafts"][2]["checks"][0]["life"],1e6/6)

    def test_layouts(self):
        d = sample()
        d["layout"] = "低速分流"
        d["stages"].reverse()
        audit(d)
        for k in ("同轴","展开"):
            d["layout"] = k
            d["stages"][1] = copy.deepcopy(d["stages"][0])
            audit(d)

    def test_profile(self):
        d = sample()
        g = d["stages"][1][0]
        g.update(beta=15, center=80/math.cos(math.radians(15)), x=[.1,-.1])
        self.assertGreater(audit(d)["stages"][1][0]["overlap"],0)

    def test_reject(self):
        for group,key,value in [
            (0,"share",.6),(0,"center",81),(0,"mn",2.5),(0,"z",[10,70]),
            (0,"span",[0,2]),(0,"factor",.9),(0,"contact",[1,[999,1],[1,1]]),
            (0,"root",[1,[100,100],[1,1]]),(1,"bearing",[1,100,3]),
            (1,"key",[1,1,1,1,1]),(1,"allow",1),(1,"fatigue",[90,10,2,3,2]),
            (2,"motor",.1),(2,"v",3),(2,"eta",[1]*5),(2,"rpm",float("nan"))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                d = sample()
                [d["stages"][0][0], d["shafts"][0][0], d][group][key] = value
                audit(d)

    def test_strength(self):
        d = sample()
        g = d["stages"][1][0]
        g["factors"] = dict(Z=[2,190,1,1], KH=[1]*4,KF=[1]*4,side=[1,1],
                            Y=[[2,1,1,1,1]]*2,root=[300]*2,contact=[1200]*2)
        r = audit(d)["stages"][1][0]
        self.assertAlmostEqual(r["root"][0],r["Ft"]/22)
        g["factors"]["contact"][1] = 10
        with self.assertRaisesRegex(ValueError,"contact"):
            audit(d)

    def test_geometry(self):
        for k,v in [(0,140),(2,41),(3,3),(5,60)]:
            d = sample()
            d["shafts"][1][0]["geometry"][k] = v
            with self.assertRaises(ValueError):
                audit(d)

    def test_link(self):
        d = sample()
        d["clearances"] = {k:[2,1,3,"合成"] for k in "箱底 箱壁 轴向 端盖 油位 拆卸空间".split()}
        with tempfile.TemporaryDirectory() as tmp:
            d["files"] = {}
            for name in ("计算书","装配图","零件图","模型"):
                p = Path(tmp)/name
                p.write_text(name,encoding="utf8")
                d["files"][name] = dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            d["review"] = {k:dict(result="通过",source="合成",location=k,evidence="模拟")
                           for k in TOPICS+["均载","相位","轴向布置"]}
            d["links"] = {k:{f:[v,k,.001] for f in d["files"]} for k,v in
                zip(["speed","shafts.2.checks.0.diameter","stages.0.0.a","stages.1.0.a",
                     "stages.0.0.gears.0.d"],[math.pi/3,40,80,80,40])}
            verify(d)
            d["links"]["speed"]["模型"][0] = 3
            with self.assertRaises(ValueError):
                verify(d)
            p.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"版本"):
                verify(d)


if __name__ == "__main__":
    unittest.main()
