"""Synthetic regression cases. No project files required."""
import tempfile
import unittest
from pathlib import Path
import ezdxf
import pymupdf
import screen
import step_screen


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def pdf(self, name, lines):
        path = self.root / (name + ".pdf")
        with pymupdf.open() as doc:
            page = doc.new_page()
            for x, y, label in lines:
                page.insert_text((x, y), label, fontname="china-s")
            doc.save(str(path))
        return path

    def test_companion(self):
        p = self.pdf("a", [(480, i*24+60, str(i)) for i in range(1, 7)]
                     + [(100+i*40, 310, str(i)) for i in range(1, 6)])
        extra = self.pdf("b", [(90, 90, "6")])
        self.assertIn("缺独立指引", screen.screen(p)[0])
        self.assertIn("续图有同号", screen.drawing_pdf(p, [extra])[0])

    def test_dimension(self):
        lines = [(90, 60, "直径 87")]
        self.assertTrue(screen.screen(self.pdf("a", lines)))
        self.assertFalse(screen.screen(self.pdf("b", lines+[(70, 150, "87")])))

    def test_blank(self):
        self.assertTrue(screen.screen(self.pdf("blank", [])))

    def test_dxf(self):
        doc = ezdxf.new(setup=True)
        path = self.root / "a.dxf"
        doc.saveas(path)
        self.assertEqual(2, len(screen.screen(path)))
        dim = doc.modelspace().add_linear_dim(base=(0, 20), p1=(0, 0), p2=(12, 0))
        dim.render()
        dim.dimension.dxf.invisible = 1
        dim.dimension.dxf.text = "32"
        doc.saveas(path)
        issues = str(screen.screen(path))
        self.assertIn("替换", issues)
        self.assertIn("不可见", issues)

    def test_faceted_arc(self):
        import math
        doc = ezdxf.new(setup=True)
        msp = doc.modelspace()
        msp.add_lwpolyline([(50 + 20 * math.cos(math.radians(a)), 20 * math.sin(math.radians(a)))
                            for a in range(0, 360, 10)], close=True)
        found = screen.faceted_arcs(msp)
        self.assertEqual(1, len(found))
        self.assertAlmostEqual(20, found[0][1], places=2)
        path = self.root / "arc.dxf"
        doc.saveas(path)
        self.assertIn("拼成", str(screen.screen(path)))
        for e in msp:
            e.dxf.layer = "TEXT_GLYPH"
        doc.saveas(path)
        self.assertNotIn("拼成", str(screen.screen(path)))
        ok = ezdxf.new(setup=True).modelspace()
        ok.add_circle((0, 0), 20)
        ok.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0), (10, 10), (0, 10), (0, 5), (3, 2)], format="xyseb")
        ok.add_lwpolyline([(i, (i % 2) * 0.5) for i in range(12)])
        self.assertFalse(screen.faceted_arcs(ok))

    def test_open_hatch(self):
        doc = ezdxf.new(setup=True)
        msp = doc.modelspace()
        h = msp.add_hatch()
        h.set_pattern_fill("ANSI31", scale=1)
        h.paths.add_polyline_path([(0, 0), (20, 0), (20, 10), (0, 10)], is_closed=True)
        msp.add_lwpolyline([(0, 10), (0, 0), (20, 0), (20, 10)])
        self.assertEqual(1, len(screen.open_hatch_edges(msp)))
        msp.add_line((0, 10), (20, 10))
        self.assertFalse(screen.open_hatch_edges(msp))

    def test_line_in_hatch(self):
        doc = ezdxf.new(setup=True)
        doc.layers.add("OUTLINE", lineweight=50)
        msp = doc.modelspace()
        h = msp.add_hatch()
        h.set_pattern_fill("ANSI31", scale=1)
        h.paths.add_polyline_path([(0, 0), (20, 0), (20, 10), (0, 10)], is_closed=True)
        msp.add_lwpolyline([(0, 0), (20, 0), (20, 10), (0, 10)], close=True, dxfattribs={"layer": "OUTLINE"})
        h.paths.add_polyline_path([(8, 3), (12, 3), (12, 7), (8, 7)], is_closed=True, flags=16)
        msp.add_lwpolyline([(8.5, 3.5), (11.5, 3.5), (11.5, 6.5), (8.5, 6.5)], close=True, dxfattribs={"layer": "OUTLINE"})
        self.assertFalse(screen.lines_in_hatch(doc, msp))
        msp.add_lwpolyline([(5, 6), (12, 6), (12, 14)], dxfattribs={"layer": "OUTLINE"})
        self.assertEqual(1, len(screen.lines_in_hatch(doc, msp)))

    def test_review_note(self):
        path = self.pdf("review", [(80, 80, "待 确 认")])
        self.assertIn("审阅限制", str(screen.screen(path)))

    def test_numeric_override(self):
        doc = ezdxf.new(setup=True)
        dim = doc.modelspace().add_linear_dim(base=(0, 10), p1=(0, 0), p2=(12, 5))
        dim["dimlfac"] = 2
        dim.render()
        d = dim.dimension
        d.dxf.text = "24"
        self.assertFalse(screen.linear_check(d))
        d.dxf.text = "Ø24.1"
        self.assertTrue(screen.linear_check(d))
        d.dxf.text = "24±0.1"
        self.assertFalse(screen.linear_check(d))

    def test_font_resources(self):
        import font_review
        path = self.root / "font.pdf"
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50, 50), "Test")
            doc.save(path)
        self.assertIn("未提取", str(font_review.inspect(path)))
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_font(fontname="F1", fontbuffer=pymupdf.Font("helv").buffer)
            page.insert_text((50, 50), "Test", fontname="F1")
            doc.save(path)
        self.assertFalse(font_review.inspect(path))


    def test_names(self):
        def parts(*names):
            return {"邻接": names}
        diff = step_screen.compare_names(parts("01 A.step"), parts("02 A.step","03 B.step"))
        self.assertEqual(["B"], diff["新增或更名"])

    def test_step(self):
        try:
            from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
            from OCP.gp import gp_Pnt
        except ImportError:
            self.skipTest("optional cadquery-ocp unavailable")
        for x in [0, 1, 7]:
            writer = STEPControl_Writer()
            writer.Transfer(BRepPrimAPI_MakeBox(gp_Pnt(x, 0, 0), 2, 2, 2).Shape(), STEPControl_AsIs)
            writer.Write(str(self.root / f"{x}.step"))
        result = str(step_screen.screen(self.root)["提示"])
        self.assertIn("交叠 4", result)
        self.assertIn("4 mm", result)


if __name__ == "__main__":
    unittest.main()
