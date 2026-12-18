"""Synthetic regression fixtures. No project files required."""
import io
import math
import tempfile
import unittest
import zipfile
from pathlib import Path

import ezdxf
import pymupdf

from archive_check import audit
from evidence import native_issues, pdf_issues, segment_issues


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_segment_change(self):
        req = {"A":{"要求":"样轴 2 25 12 30 42 轴颈"}}
        row = {"证据":"第2段，直径、长、起止(25, 15, 30, 45)"}
        rows = {"A":{"轴":row}}
        self.assertEqual(len(segment_issues(req, rows)), 2)
        req["A"]["要求"]="样轴 2 25 15 30 45 轴颈"
        self.assertFalse(segment_issues(req, rows))

    def test_view(self):
        for x in (40, 240):
            pdf = self.root / f"{x}.pdf"
            with pymupdf.open() as doc:
                p = doc.new_page(width=300, height=200)
                p.insert_text((x, 50), "42")
                p.insert_text((30, 75), "142")
                doc.save(pdf)
            rule = dict(类型="视图文字",名称="长度",页=1,区域=[0,0,.5,.5],必含=["42"])
            self.assertEqual(bool(pdf_issues(pdf,[rule])), x==240)

    def test_contour(self):
        for teeth in (False,True):
            pdf=self.root/f"gear{teeth}.pdf"
            with pymupdf.open() as doc:
                page=doc.new_page(width=300,height=300)
                pts=[]
                for i in range(361):
                    r=98 if teeth and i%4==0 else 102
                    a=math.radians(i)
                    pts.append((150+r*math.cos(a),150+r*math.sin(a)))
                page.draw_polyline(pts)
                doc.save(pdf)
            rules=[dict(类型="简化齿轮",名称="示例",页=1,圆心=[150,150],采样半径=100,最大扇区数=8),
                   dict(类型="连续圆轮廓",名称="外径",页=1,圆心=[150,150],半径=102,容差=.1,最小覆盖率=.95)]
            self.assertEqual(len(pdf_issues(pdf,rules)),2 if teeth else 0)

    def test_plain_text(self):
        doc=ezdxf.new(setup=True)
        m=doc.modelspace()
        m.add_text("42")
        self.assertTrue(native_issues(doc))
        m.add_linear_dim(base=(0,5),p1=(0,0),p2=(42,0)).render()
        self.assertFalse(native_issues(doc))

    def test_archive(self):
        stage=self.root/"stage"
        stage.mkdir()
        (stage/"a.txt").write_bytes(b"new")
        (stage/"b.txt").write_bytes(b"new")
        archive=self.root/"bundle.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("a.txt",b"old")
            z.writestr("c.txt",b"new")
        self.assertEqual(len(audit(stage,archive)),3)


if __name__=="__main__":
    unittest.main()
