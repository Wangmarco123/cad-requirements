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
