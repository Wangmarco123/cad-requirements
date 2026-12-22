import json
import unittest
from pathlib import Path
from fixture import calculate, verify, rank


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((Path(__file__).resolve().parents[1]/"examples/fixture.json").read_text(encoding="utf8"))

    def test_numeric(self):
        v=calculate(self.p)
        self.assertEqual((v["年件数"],v["毛坯数"],v["所需夹紧力"]),(421,211,2700))
        self.assertAlmostEqual(v["误差上界"],0.0475)
        self.assertEqual(v["分钟进给"],160)
        self.assertAlmostEqual(v["扭矩"],9.45)
        self.assertEqual(rank(self.p["定位点"][:-1]),5)

    def test_reject(self):
        c=self.p["定位点"]
        for k,v in [("定位点",c[:-1]),("定位点",c+c[:1]),("定位点",c[:-1]+c[:1]),
                    ("联坯长度",[109,48,2,4,2]),("装夹工序","10"),("装配实例",{}),
                    ("盲孔",[["a",44,20,25,15,3]]),("壁厚",[float("nan"),1]),
                    ("切削",[1500,0.2,63,500,0.08,4,0.8,0.1]),
                    ("误差",[0.01,0.02,80,100,0.01,0.01,0.047]),
                    ("夹紧",[350,50,40,20,60,0.2,1.5,2699,4000]),
                    ("夹紧",[350,50,400,20,60,0.2,1.5,3000,4000])]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                calculate({**self.p,k:v})

    def test_cross(self):
        all_values={**calculate(self.p),**self.p["共享"]}
        rows={name:{"夹具复核":{k:[all_values[k],"模拟"] for k in keys}}
              for name,keys in self.p["联查"].items()}
        verify(self.p,rows)
        rows["总装图"]["夹具复核"]["工序"][0]="10"
        with self.assertRaises(ValueError):
            verify(self.p,rows)

    def test_blocks(self):
        import tempfile
        import ezdxf
        from fixture_blocks import build
        data=json.loads((Path(__file__).resolve().parents[1]/"examples/fixture_blocks.json").read_text(encoding="utf8"))
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"blocks.dxf"
            build(data,file)
            doc=ezdxf.readfile(file)
            self.assertFalse(doc.audit().errors)
            self.assertEqual(len(doc.blocks["P04"].query("ARC")),2)
            self.assertEqual(len(doc.blocks["机械加工工序卡"].query("ATTDEF")),6)
            with self.assertRaises(ValueError):
                build(data,file)
            with self.assertRaises(ValueError):
                build([["p","削边销",[5,6],"test"]],Path(tmp)/"bad.dxf")

    def test_drill(self):
        p={**self.p,"加工方式":"钻削","切削":[1,1,20,500,0.1,1,0.8,3],
           "钻削实测":[2,40],"螺旋压板":[6,2,0.3,60,90,0.9]}
        self.assertAlmostEqual(calculate(p)["切向力"],200)
        with self.assertRaises(ValueError):
            calculate({**p,"钻削实测":[2,90]})
        for mode in ("车削","镗削"):
            self.assertEqual(calculate({**p,"加工方式":mode})["分钟进给"],50)

    def test_report(self):
        import hashlib
        import tempfile
        from fixture import compare_model
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"model.step"
            path.write_bytes(b"test")
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            report=Path(tmp)/"review.json"
            values={k+"/A":[6 if k not in ("装入","取出") else 8] for k in ("装入","进刀","切削","退刀","取出")}
            report.write_text(json.dumps(dict(sha256=sha,criteria="b"*64,issues=[],夹具净距=values)))
            self.p["三维联查"]=dict(模型=str(path),报告=str(report),模型摘要=sha,条件摘要="b"*64,
                                  报告摘要=hashlib.sha256(report.read_bytes()).hexdigest())
            compare_model(self.p)
            with self.assertRaises(ValueError):
                compare_model({**self.p,"刀具净距":[7,3]})
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                compare_model(self.p)
