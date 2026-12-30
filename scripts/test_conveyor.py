import copy
import json
import math as m
import tempfile
import unittest
from pathlib import Path
import ezdxf
import conveyor as cv
import conveyor_geometry as geo


def sample(kind):
    p = 100*m.sin(m.pi/12)
    roller = 100*m.sin(m.pi/24)
    pitch = 6*p
    chain = dict(节距=p, 中心距=pitch, 滚子直径=roller, 齿数=12, 链节数=24,
                 齿根径=100-roller, 齿顶径=100+roller, 齿顶净距=3, 调整量=0, 磨损余量=0)
    d = dict(设备=kind, 电机转速=1200, 带轮速比=2, 减速比=10, 电机额定功率=3, 滑差=0,
             额定输出转矩=500, 工况系数=1.2, 带效率=.95, 减速效率=.94, 联轴效率=.99,
             速度容差=.01, 联轴器容量=500, 许用径向力=1500, 压轴力=700, 拉力=400,
             直径定义="滚筒外径", 原始直径=100, 直径容差=.001, 速度=m.pi*.1)
    if kind == "带式":
        d.update(滚筒直径=100, 带宽=400, 物料宽=350, 单边余量=25, 摩擦系数=.4, 包角=180,
                 松边张力=300, 许用张力=900, 托辊间距=600, 线重=40, 允许垂度比=.02,
                 承载阻力=200, 回程阻力=150, 附加阻力=50, 跨内最小张力=300, 带长=9000,
                 伸长率=.01, 行程=60, 安装储备=15, 尾部单股张力=300, 张紧容量=700)
    elif kind == "刮板链":
        d.update(链=chain, 直径定义="链轮分度圆", 速度=12*p/1000, 槽宽=300, 料高=100,
                 填充率=.5, 堆密度=800, 物料速度=.3, 输送长度=pitch, 长度容差=.01, 链板线质量=12,
                 底摩擦=.3, 壁阻力=20, 链摩擦=.2, 附加阻力=20, 重侧占比=.6, 单链预紧=50,
                 单链许用力=500, 支点跨度=200, 截面模量=1000, 刮板许用应力=90, 刮板宽=280,
                 附件节数=4, 左右相位差=0, 最小侧隙=10, 底隙=8, 最小底隙=6, 附件最远距=40,
                 转弯净半径=110, 转弯余量=10, 单板设计力=200, 单侧连接容量=180)
    else:
        d.update(链=chain, 滚筒直径=100, 壁厚=4, 辊距=pitch, 最短件长=3*pitch, 筒跨=500,
                 弹性模量=206000, 单辊载荷=500, 许用应力=120, 许用挠度=.4, 牵引系数=.5,
                 有效正压力=1000, 辊数=4, 辊间净距=5, 最少支点=3, 各辊阻力=[100]*4,
                 各级链线=[[0,0],[30,30],[0,0]], 级效率=.96, 链线间距=28, 单级许用力=600,
                 链宽=20, 链侧隙=5, 共面容差=.1, 预紧力=20)
    return d


def beam():
    return dict(支座=[0,400], 载荷=[[0,0,0,20000],[200,300,-400,-20000]],
                截面=[[0,25,1],[200,25,1],[400,25,1]], 许用等效应力=100)


class Cases(unittest.TestCase):
    def test_calculation(self):
        for kind in cv.KINDS:
            d = sample(kind)
            self.assertAlmostEqual(cv.calculate(d)["工作转速"], 60)
        self.assertAlmostEqual(cv.calculate(sample("带式"))["工作转矩"], 20)
        self.assertAlmostEqual(cv.calculate(sample("刮板链"))["输送量"], 12.96)
        r = cv.calculate(sample("滚筒链"))
        self.assertGreater(r["第1级有效链力"], r["第2级有效链力"])
        self.assertAlmostEqual(r["设计拉力"], sum(100/.96**i for i in range(4)))

    def test_reject(self):
        for kind, invalid in {
            "带式": dict(滚筒直径=90, 带宽=399, 松边张力=20, 线重=300, 行程=59,
                       电机额定功率=.01, 滑差=1, 包角=370, 额定输出转矩=5,
                       压轴力=1501, 拉力=True, 速度=float("nan"), 联轴器容量=1),
            "刮板链": dict(直径定义="滚筒外径", 左右相位差=1, 最小侧隙=11, 底隙=4, 附件节数=5,
                         单链许用力=300, 单侧连接容量=119, 转弯净半径=99, 填充率=2),
            "滚筒链": dict(最短件长=460, 各级链线=[[0,0],[0,0],[30,30]], 壁厚=50,
                         许用挠度=.0001, 许用应力=.001, 级效率=1.1, 有效正压力=10,
                         各辊阻力=[100], 单级许用力=350, 辊数=4.5, 辊距=100)
        }.items():
            for key, val in invalid.items():
                with self.subTest(key=key), self.assertRaises(ValueError):
                    cv.calculate({**sample(kind), key:val})
        d = sample("滚筒链")
        d["各级链线"][1][0] += .2
        with self.assertRaises(ValueError):
            cv.calculate(d)

    def test_chain(self):
        c = sample("滚筒链")["链"]
        for key, v in dict(链节数=25, 中心距=120, 磨损余量=1, 齿根径=89, 齿数=11).items():
            with self.assertRaises(ValueError):
                cv.chain({**c, key:v})
        self.assertAlmostEqual(cv.chain({**c, "中心距":c["中心距"]-2, "调整量":3, "磨损余量":1})["分度圆"], 100)

    def test_beam(self):
        d = sample("带式")
        d["轴系"] = beam()
        r = cv.calculate(d)
        self.assertEqual(r["左反力"], [-150,200])
        self.assertAlmostEqual(r["危险截面"][6], 50000)
        self.assertEqual(geo.diagrams(r)["转矩"][2:4], [(200,20000),(200,0)])
        d["轴系"]["载荷"][0][-1] = 1
        with self.assertRaises(ValueError):
            cv.calculate(d)
        d["轴系"] = beam()
        d["轴系"]["截面"].pop(1)
        with self.assertRaises(ValueError):
            cv.calculate(d)

    def test_paths(self):
        d = sample("刮板链")
        pins = geo.chain_pins(d["链"])
        self.assertEqual(len(pins),24)
        self.assertEqual(geo.scraper_positions(d),pins[::4])
        report = cv.shaft(beam())
        rows = {k:(i*100,.001,"0") for i,k in enumerate(geo.diagrams(report))}
        lines = geo.add_diagrams(ezdxf.new().modelspace(),report,1,rows)
        self.assertEqual(len(lines),6)
        self.assertEqual(lines["转矩"].dxftype(),"LWPOLYLINE")

    def test_native(self):
        s = ezdxf.new().modelspace()
        c = sample("滚筒链")["链"]
        r = c["滚子直径"]/2
        profile = [[50,0,r,-97.5,-165],[50*m.cos(m.pi/12),50*m.sin(m.pi/12),r,-82.5,195]]
        arcs = geo.sprocket(c, profile)
        entities = geo.add_profile(s, arcs, "0")
        geo.check_profile(entities[::-1], arcs)
        entities[0].dxf.radius += .02
        with self.assertRaises(ValueError):
            geo.check_profile(entities, arcs)
        profile[0][-1] += 1
        with self.assertRaises(ValueError):
            geo.sprocket(c, profile)
        pts = geo.roller_centres(150, 80, 6)
        circles = [s.add_circle(x,40) for x in pts]
        geo.check_rollers(circles, pts, 80)
        circles[3].dxf.center = (460,0)
        with self.assertRaises(ValueError):
            geo.check_rollers(circles, pts, 80)

    def test_layout(self):
        self.assertEqual(len(geo.roller_section(80,400,4,20,47,14)["筒壁"]),2)
        with self.assertRaises(ValueError):
            geo.roller_section(80,400,4,20,75,14)
        for x in [85,95]:
            with self.assertRaises(ValueError):
                geo.layout({"主视":[x,0,10,10]}, [100,80], {"签栏":[90,0,10,10]}, 2)
        geo.layout({"主视":[78,0,10,10]}, [100,80], {"签栏":[90,0,10,10]}, 2)

    def test_evidence(self):
        plan = {"参数":sample("带式"),"对象":{"总装":{"尺寸":{"带宽":0},"检查项":["防滑"]}}}
        a = {"对象":["总装"],"输送计划":plan}
        row = {"摘要":"a"*64,"输送复核":{"文件摘要":"a"*64,"计划摘要":cv.digest(plan),
               "实测":{"带宽":400},"检查":{"防滑":dict(状态="通过",位置="A",依据="B",实测="C")}}}
        cv.verify(a, {"总装":row})
        for key,val in dict(文件摘要="b"*64,计划摘要="",实测={"带宽":401},检查={}).items():
            bad = copy.deepcopy(row)
            bad["输送复核"][key] = val
            with self.assertRaises(ValueError):
                cv.verify(a, {"总装":bad})

    def test_parts(self):
        d = sample("带式")
        bearing = dict(额定动载荷=6000,当量动载荷=300,要求小时=10000,类型="球",最小径向系数=1)
        d.update(轴系=beam(),轴承={"左":bearing,"右":bearing},
                 平键=dict(轴径=25,键宽=8,有效接触高=3,有效长度=20,许用剪应力=50,许用挤压应力=60),
                 张紧座=dict(长孔全长=80,螺栓直径=12,单端储备=4,导程=2,可用螺纹=70),
                 回程=dict(间距=800,线重=20,最小张力=300,允许垂度比=.02),
                 机架=dict(支腿跨距=1200,均布线载=1,惯性矩=200000,弹性模量=206000,
                          截面模量=6000,许用应力=100,许用挠度=2))
        report = cv.calculate(d)
        self.assertEqual(report["调整圈数"],30)
        self.assertAlmostEqual(report["键挤压应力"],32)
        for part, field in [("平键","有效长度"), ("机架","惯性矩"), ("张紧座","长孔全长"), ("回程","最小张力")]:
            bad = copy.deepcopy(d)
            bad[part][field] = 1
            with self.assertRaises(ValueError):
                cv.calculate(bad)
        bearing["额定动载荷"] = 300
        with self.assertRaises(ValueError):
            cv.calculate(d)
        d = sample("滚筒链")
        d["辊列复核"] = dict(首端边距=60,末端边距=60,实测辊数=4,实测长度=d["辊距"]*3+120,允许偏差=.1)
        cv.calculate(d)
        d["辊列复核"]["实测辊数"] = 5
        with self.assertRaises(ValueError):
            cv.calculate(d)

    def test_release(self):
        import contextlib
        import io
        import ledger
        import release
        self.assertTrue(cv.applies({"要求":"动力滚筒输送机整机设计"}))
        self.assertFalse(cv.applies({"要求":"带式输送机滚筒局部复绘"}))
        with tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO()):
            root = Path(td)
            stage = root/"stage"
            stage.mkdir()
            doc = stage/"data.txt"
            doc.write_text("400", encoding="utf8")
            plan = {"参数":sample("带式"),"对象":{"表":{"尺寸":{"带宽":0},"检查项":["宽度"]}}}
            a = dict(要求="合成数据检查",编号="A",专项="输送机械",来源="试验",对象=["表"],输送计划=plan)
            (root/"R0001.json").write_text(json.dumps(dict(来源=["试验"],新增=[a],变更={})),encoding="utf8")
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                ledger.run(root,"plan")
            version = json.loads(buf.getvalue())["版本"]
            evidence = dict(计划摘要=cv.digest(plan),文件摘要=ledger.sha(doc),实测=dict(带宽=400),
                            检查={"宽度":dict(状态="通过",位置="表",依据="合成",实测="400")})
            row = dict(文件=str(doc),摘要=ledger.sha(doc),状态="通过",位置="表",证据="合成",输送复核=evidence)
            review = dict(版本=version,用途="final",核对={"A":{"表":row}})
            def run():
                (root/"R0001.复核.json").write_text(json.dumps(review),encoding="utf8")
                release.release("final",root,stage)
            run()
            evidence["实测"]["带宽"] = 401
            with self.assertRaisesRegex(ValueError,"带宽"):
                run()

    def test_route(self):
        import dispatch
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"sample.conveyor.json"
            for d, code in [(sample("带式"),0), ({},1)]:
                p.write_text(json.dumps(d), encoding="utf8")
                self.assertEqual(dispatch.run(p,"")[dispatch.CAD]["退出码"],code)


if __name__ == "__main__":
    unittest.main()
