import re
"""Synthetic checks for geometry, drawings and release controls."""
import json
from pathlib import Path
import tempfile
import unittest

import ezdxf
from features import drawing
from ledger import sha
from preflight import enforce
from geometry import solid_scan, run
from section_probe import compare

try:
    import cadquery as cq
except ImportError:
    cq = None


class Tests(unittest.TestCase):
    def test_label_suffix(self):
        import check_cad
        for ok in ["%%c<>H7/k6", "<>%%p0.036", "%%c<>k6", "4×%%c<>", "M<>", "R<>", "<>\\S+0.02^-0.01;"]:
            self.assertFalse(re.search("[0-9]", check_cad.strip_suffix(ok)), ok)
        for bad in ["<> 32", "%%c<>H7 40", "50<>"]:
            self.assertTrue(re.search("[0-9]", check_cad.strip_suffix(bad)), bad)

    def test_dispatch(self):
        from dispatch import routes,run,CAD,VIS,MODEL,MOTION
        self.assertEqual(routes('a.PDF'),[CAD])
        self.assertEqual(routes('a.mp4'),[MOTION,VIS])
        self.assertEqual(routes('a.blend'),[MODEL,MOTION,VIS])
        self.assertFalse(routes('a.dwg'))
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/'a.png'
            image.touch()
            self.assertIn('未核',run(image,'总装图')[CAD])
        self.assertIn('未核',run(__file__,'')['原软件'])

    def test_calculation(self):
        from screen import drawing_pdf
        import pymupdf
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'calc.pdf'
            with pymupdf.open() as doc:
                page=doc.new_page()
                for i in range(4):page.insert_text((90,90+i*30),'x=1')
                doc.save(p)
            self.assertIn('疑似计算页',str(drawing_pdf(p)))

    def test_required(self):
        import pymupdf
        from screen import drawing_pdf
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'doc.pdf'
            with pymupdf.open() as doc:
                for text in ['145°','2:1  45°']:
                    doc.new_page().insert_text((90,90),text)
                doc.save(p)
            def check(i):
                return '未找到必查' in str(drawing_pdf(p,required=[(i,'45°')]))
            self.assertTrue(check(1))
            self.assertFalse(check(2))
            with self.assertRaises(ValueError):check(3)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_ratio(self):
        m = ezdxf.new().modelspace()
        m.add_text("电动机 800 r/min 带传动 4 输出 200 r/min")
        m.add_linear_dim(base=(0, 2), p1=(0, 0), p2=(3, 0))
        self.assertFalse(drawing(m))
        m.add_text("电动机 800 r/min 带传动 4 输出 210 r/min")
        self.assertIn("转速", str(drawing(m)))

    def test_group(self):
        m = ezdxf.new().modelspace()
        m.add_text("2-%%c8")
        m.add_circle((0, 0), 4)
        m.add_linear_dim(base=(0, 2), p1=(0, 0), p2=(3, 0))
        self.assertTrue(drawing(m))
        m.add_circle((20, 0), 4)
        self.assertFalse(drawing(m))

    def test_gate(self):
        p = self.root / "model.ipt"
        p.write_bytes(b"fixture")
        with self.assertRaises(ValueError):
            enforce(p,{})
        row = dict(状态="已复核",位置="A",依据="B",实测="C")
        review = {"初筛":{sha(p):{"原生接口实测":row}}}
        enforce(p,review)
        p.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            enforce(p,review)

    @unittest.skipUnless(cq, "cadquery")
    def test_void(self):
        a = cq.Workplane().box(10,10,10)
        p = self.root / "part.step"
        a.cut(cq.Workplane().box(2,2,2)).val().exportStep(str(p))
        self.assertIn("封闭内腔",str(solid_scan(p)))

    @unittest.skipUnless(cq, "cadquery")
    def test_section(self):
        p = self.root / "part.step"
        cq.Workplane().box(10,10,10).val().exportStep(str(p))
        doc = ezdxf.new()
        f = self.root / "part.dxf"
        for x in [-5,5]:
            doc.modelspace().add_line((x,-5),(x,5))
        doc.saveas(f)
        data = dict(ray=[[-10,0,0],[10,0,0]],view=[[-10,0],[10,0]],
                    step=p,dxf=f,layers=["0"],tolerance=.01)
        self.assertFalse(compare(data)["需复查"])
        doc.modelspace().add_lwpolyline([(2,-3), (2,3)])
        doc.saveas(f)
        self.assertTrue(compare(data)["需复查"])
        doc = ezdxf.new()
        doc.modelspace().add_lwpolyline([(-5,-3),(5,-3),(5,3),(-5,3)], close=True)
        doc.saveas(f)
        self.assertFalse(compare(data)["需复查"])
        doc.modelspace().add_line((2,-3),(2,3))
        doc.saveas(f)
        self.assertTrue(compare(data)["需复查"])

    @unittest.skipUnless(cq, "cadquery")
    def test_motion(self):
        for x in (0,5):
            cq.Workplane().box(2,2,2).translate((x,0,0)).val().exportStep(str(self.root/f"{x}.step"))
        p = self.root / "plan.json"
        p.write_text(json.dumps([dict(name="pair",moving=["0.step"],fixed=["5.step"],
                                      mode="translate",samples=[0,5,10],axis=[1,0,0])]))
        self.assertEqual([False,True,False],[r["异常"] for r in run(p)])

    @unittest.skipUnless(cq, "cadquery")
    def test_offset(self):
        base = cq.Workplane().box(25,25,10)
        for x in [-.2,.2]:
            base=base.cut(cq.Workplane().cylinder(12,3).translate((x,0,0)))
        p = self.root / "holes.step"
        base.val().exportStep(str(p))
        self.assertIn("近重合",str(solid_scan(p)))


if __name__=="__main__":
    unittest.main()
