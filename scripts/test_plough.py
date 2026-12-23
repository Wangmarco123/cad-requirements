import copy
import tempfile
import unittest
from pathlib import Path
import ezdxf
import plough as m


def sample():
    return dict(units="mm,deg,kPa",soil="合成介质甲",type="测试面",target="碎土",
                basis="合成控制点，非工程选型",selection="碎土演示用",depth=135,width=240,
                kPa=39.2266,kgf_cm2=0.4,blade_deg=45,subdivisions=4,
                stations=[[0,0,0,45,-100,210],[60,25,0,34,-95,220],[240,52,0,58,-90,175]],
                extrema=[45,34,60,58],planes=dict(turn=[40,60],crush=[25,65],template=[20,85]))


class PloughTests(unittest.TestCase):
    def test_six(self):
        for k,target in ((39.2266,"碎土"),(88.25985,"翻垡")):
            for depth in (135,155,175):
                p=dict(sample(),depth=depth,kPa=k,kgf_cm2=k/98.0665,target=target,selection=target+"模拟")
                data=m.calculate(p)
                self.assertAlmostEqual(data["force_N"],k*depth*.24)
                self.assertAlmostEqual(data["ratio"],240/depth)
                for name,curves in data["sections"].items():
                    for h,curve in zip(p["planes"][name],curves):
                        for x,y,z in filter(None,curve):
                            self.assertAlmostEqual(dict(turn=x,crush=y,template=(x+y)/2**.5)[name],h)
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"test.dxf"
            m.drawing(data,f)
            doc=ezdxf.readfile(f)
            self.assertFalse(doc.audit().errors)
            for layer in ("TURN0","CRUSH1","TEMPLATE0","ANGLE","GUIDE","TOP","SIDE","FRONT"):
                self.assertTrue(doc.modelspace().query('*[layer=="'+layer+'"]'))

    def test_dispatch(self):
        import dispatch
        p=Path(__file__).resolve().parents[1]/"examples/synthetic.plough.json"
        self.assertEqual(dispatch.run(p,"")[dispatch.CAD]["退出码"],0)

    def test_gaps(self):
        p=sample()
        p["stations"][1][-1]=20
        p["planes"]=dict(turn=[60],crush=[60],template=[85])
        d=m.calculate(p)
        self.assertIsNone(d["sections"]["turn"][0][4])
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"gap.dxf"
            m.drawing(d,f)
            self.assertEqual(len(ezdxf.readfile(f).modelspace().query('*[layer=="TURN0"]')),2)

    def test_input(self):
        for field,value in (("depth",-1),("width",True),("kPa",float("nan")),("kgf_cm2",1),
                            ("units","rad"),("target","翻垡"),("extrema",[45,34,61,58])):
            with self.assertRaises(ValueError):
                m.calculate(dict(sample(),**{field:value}))
        p=sample()
        p["planes"]["turn"]=[999]
        with self.assertRaises(ValueError):
            m.calculate(p)

    def test_release(self):
        p=sample()
        a={"要求":"水平直元线法","犁体计划":p}
        self.assertTrue(m.applies({"要求":"犁体曲面"}))
        data=m.calculate(p)
        row={"摘要":"a"*64,"犁体复核":dict(对象="图",文件摘要="a"*64,计算摘要=m.digest(data),
             ratio=data["ratio"],force_N=data["force_N"],
             **dict.fromkeys("三视图 导向 元线角 翻土 碎土 样板 性能尺寸 图模书".split(),"合成核对记录供测试"))}
        m.verify(a,{"图":row})
        for key in row["犁体复核"]:
            bad=copy.deepcopy(row)
            bad["犁体复核"][key]=""
            with self.assertRaises(ValueError):
                m.verify(a,{"图":bad})


if __name__=="__main__":
    unittest.main()
