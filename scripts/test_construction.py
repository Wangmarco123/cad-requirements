"""合成教学几何，无工程尺寸或客户素材。"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import ezdxf
import architecture as ar


def sample():
    d = ezdxf.new("R2018", setup=True)
    m = d.modelspace()
    def line(a,b):
        return m.add_line(a,b).dxf.handle
    def contour(h,x,y,z):
        h.paths.add_polyline_path([(x,x),(y,x),(y,y),(x,y)], is_closed=True, flags=z)
    h = m.add_hatch()
    h.set_pattern_fill("AR-CONC", scale=0.7,style=0)
    contour(h,0,80,1)
    contour(h,30,50,0)
    left = line((0,0),(0,80))
    base = line((0,0),(80,0))
    arc = m.add_arc((120,0),20,0,90)
    leaf = line((120,0),(120,20))
    tag = m.add_text("压顶",height=3).set_placement((5,87))
    rules = [
        dict(类型="材料",填充=h.dxf.handle,允许图案=["AR-CONC"]),
        dict(类型="连接",构件=left,构件端="start",支座=base,支座端="start",接点=[0,0]),
        dict(类型="开启",弧=arc.dxf.handle,门扇=leaf,铰点=[120,0],半径=20,
             扇端="end",闭合点=[140,0],开启点=[120,20]),
        dict(类型="剖面",采样点=[40,40],角色="空腔",填充层=["0"]),
        dict(类型="节点",部位="压顶",范围=[-2,-2,85,95],要素=[
            dict(句柄=tag.dxf.handle,图元="TEXT",文字="压顶"),dict(句柄=left,图元="LINE")]),
        dict(类型="碎线",范围=[0,0,80,80],短线阈值=4,数量上限=3)]
    for i,r in enumerate(rules):
        r.update(位置=f"示例区{i+1}",容差=0.01)
    return d,rules


class Construction(unittest.TestCase):
    def setUp(self):
        self.d,self.rules = sample()
        self.m = self.d.modelspace()

    def issues(self):
        return ar.inspect(self.d,self.rules)["偏差"]

    def test_positive(self):
        self.assertEqual(self.issues(),[])

    def test_material(self):
        self.m.query("HATCH")[0].set_pattern_fill("ANSI31",style=0)
        self.assertIn("A01",self.issues()[0])

    def test_boundary_and_scale(self):
        ref = self.m.add_lwpolyline([(0,0),(70,0),(70,80),(0,80)],close=True)
        self.rules[0].update(边界=ref.dxf.handle,比例范围=[1,2])
        self.assertEqual(len(self.issues()),2)

    def test_missing_support(self):
        self.rules[1]["支座"]="INVALID"
        with self.assertRaisesRegex(ValueError,"找不到"):
            self.issues()

    def test_island(self):
        self.m.query("HATCH")[0].dxf.hatch_style=2
        with self.assertRaisesRegex(ValueError,"孤岛"):
            self.issues()

    def test_layer_change(self):
        other,_=sample()
        other.layers.get("0").dxf.color=2
        self.assertIn("0",ar.compare(self.d,other)["图层变化"])

    def test_support(self):
        self.d.entitydb[self.rules[1]["支座"]].dxf.start=(0,-2)
        self.assertIn("A02",self.issues()[0])

    def test_door(self):
        self.m.query("ARC")[0].dxf.end_angle=85
        self.assertIn("A03",self.issues()[0])
        self.m.query("ARC")[0].dxf.end_angle=90
        self.d.entitydb[self.rules[2]["门扇"]].dxf.end=(120,17)
        self.assertIn("A03",self.issues()[0])

    def test_section(self):
        self.rules[3].update(采样点=[10,10],角色="投影")
        self.assertIn("A04",self.issues()[0])
        self.rules[3].update(角色="剖切")
        self.assertFalse(self.issues())
        self.rules[3].update(采样点=[40,40])
        self.assertIn("A04",self.issues()[0])

    def test_node(self):
        self.m.query("TEXT")[0].dxf.insert=(110,100)
        self.assertIn("A05",self.issues()[0])

    def test_fragments(self):
        for x in range(6):
            self.m.add_circle((10+x,10),.2)
        self.assertIn("A06",self.issues()[0])

    def test_compare(self):
        d,_=sample()
        self.assertFalse(ar.compare(self.d,d)["新增或修改后"])
        line=d.modelspace().query("LINE")[0]
        a,b=line.dxf.start,line.dxf.end
        d.modelspace().delete_entity(line)
        d.modelspace().add_line(b,a)
        self.assertFalse(ar.compare(self.d,d)["新增或修改后"])
        d.modelspace().query("ARC")[0].dxf.end_angle=50
        d.modelspace().query("HATCH")[0].set_pattern_fill("ANSI31",style=0)
        diff=ar.compare(self.d,d)
        self.assertEqual({r["类型"] for r in diff["新增或修改后"]},{"ARC","HATCH"})

    def test_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"now.dxf"
            prior=Path(tmp)/"prior.dxf"
            self.d.saveas(src)
            self.m.add_line((7,9),(8,10))
            self.d.saveas(prior)
            plan=dict(范围={code:"示例区" for code in ar.CODES.values()},检查项=self.rules,
                      原版=str(prior),原版摘要=ar.digest(prior))
            actual=json.loads(json.dumps(ar.report(src,self.rules,prior)))
            review=dict(对象="模拟",交付摘要="a",回读=str(src),程序报告=actual,
                        专业核查={k:dict(状态="通过",位置="示例",依据="合成图",观察=k+"实查")
                        for k in ar.CODES.values()})
            ar.verify(plan,review,"a","模拟")
            with self.assertRaises(ValueError):
                ar.verify(plan,review,"b","模拟")
            review["专业核查"]["A08"]["观察"]=""
            with self.assertRaisesRegex(ValueError,"A08"):
                ar.verify(plan,review,"a","模拟")
            review["专业核查"]["A08"]["观察"]="逐区复验"
            self.d.saveas(src)
            with self.assertRaisesRegex(ValueError,"回读"):
                ar.verify(plan,review,"a","模拟")

    def test_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stage=root/"stage"
            stage.mkdir()
            file=stage/"sample.txt"
            file.write_text("synthetic",encoding="utf8")
            src=root/"read.dxf"
            self.d.saveas(src)
            scope={k:"示例区" for k in ar.CODES.values()}
            scope["A07"]="不适用：新绘无基线"
            plan=dict(范围=scope,检查项=self.rules)
            req=dict(编号="B",来源="模拟",要求="建筑详图",对象=["模拟"],建筑计划={"模拟":plan})
            ledger=root/"R0001.json"
            ledger.write_text(json.dumps(dict(来源=["模拟"],新增=[req],变更={})),encoding="utf8")
            version=hashlib.sha256(ar.digest(ledger).encode()).hexdigest()
            row=dict(文件=str(file),摘要=ar.digest(file),状态="通过",位置="示例区",证据="合成")
            def release():
                data=dict(版本=version,用途="final",核对={"B":{"模拟":row}})
                (root/"R0001.复核.json").write_text(json.dumps(data),encoding="utf8")
                return subprocess.run([sys.executable,"-B","-X","utf8",
                    str(Path(__file__).with_name("release.py")),"final",str(root),str(stage)],
                    capture_output=True,encoding="utf8",timeout=60)
            self.assertIn("建筑复核",release().stderr)
            row["建筑复核"]=dict(对象="模拟",交付摘要=row["摘要"],回读=str(src),
                程序报告=ar.report(src,self.rules),专业核查={
                    k:dict(状态="通过",位置="示例",依据="合成",观察=k+"检查") for k in scope if k!="A07"})
            normal=release()
            self.assertEqual(normal.returncode,0,normal.stderr)
            self.m.query("ARC")[0].dxf.end_angle=45
            self.d.saveas(src)
            row["建筑复核"]["程序报告"]=ar.report(src,self.rules)
            self.assertIn("A03",release().stderr)
