import tempfile
import unittest
from pathlib import Path

import ezdxf
import pymupdf as f
from native_plot import report, verify, K


class NativePlot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pdf = Path(tmp.name)/"sheet.pdf"
        self.dxf = Path(tmp.name)/"sheet.dxf"
        self.doc = ezdxf.new()
        m = self.doc.modelspace()
        self.h = m.add_hatch()
        self.h.set_pattern_fill("ANSI31", scale=2)
        self.h.paths.add_polyline_path([(0, 0), (10, 0), (10, 10), (0, 10)])
        self.line = m.add_line((0, 0), (10, 0), dxfattribs={"lineweight": 18})
        self.other = m.add_line((0, 2), (10, 2))
        self.rules = [
            dict(类型="定位", 区域=[8, 6, 39, 20], 文字="TEST", 中心=[15, 13], 容差=2),
            dict(类型="碰撞", 区域=[8, 6, 39, 20], 内缩=.25),
            dict(类型="填充", 区域=[21, 31, 29, 39], 句柄=self.h.dxf.handle,
                 图案="ANSI31", 比例=[1.9, 2.1], 墨占比=[.05, .55]),
            dict(类型="线型", 区域=[10, 49, 30, 52], 句柄=self.line.dxf.handle,
                 线型="CONTINUOUS", 线宽=18, 伴线=self.other.dxf.handle, 间距=[1.99, 2.01], 纸面线段数=[2, 2])]
        for r in self.rules:
            r.update(页=1, 位置=r["类型"])
        self.plan = {"检查项": self.rules}

    def run_case(self, x=10, ink=True, collision=False, cross=False, dashed=True):
        with f.open() as doc:
            p = doc.new_page()
            p.insert_text((x*K, 15*K), "TEST", fontsize=12)
            if collision:
                p.insert_text((14*K, 16*K), "ABC", fontsize=10)
            if cross:
                p.draw_line((8*K, 14*K), (23*K, 14*K))
            if ink:
                for i in range(20, 31):
                    p.draw_line((i*K, 30*K), (i*K, 40*K), width=.6)
            p.draw_line((9*K, 50*K), (18*K, 50*K))
            if dashed:
                p.draw_line((22*K, 50*K), (32*K, 50*K))
            doc.save(self.pdf)
        self.doc.saveas(self.dxf)
        return report(self.pdf, self.dxf, self.plan)

    def test_ok_and_binding(self):
        data = self.run_case()
        self.assertFalse(data["偏差"] or data["未核"], data)
        row = dict(打印=str(self.pdf), 回读=str(self.dxf), 程序报告=data,
                   交付摘要=data["打印摘要"], 原生软件="模拟", 打印设置="测试", 放大观察="测试")
        verify(self.plan, row, self.pdf)
        self.run_case(x=21)
        with self.assertRaises(ValueError):
            verify(self.plan, row, self.pdf)

    def test_drift(self):
        self.assertIn(1, self.run_case(x=21)["偏差"])

    def test_outside_cell(self):
        self.rules[0]["区域"][2] = 17
        self.assertIn(1, self.run_case()["偏差"])

    def test_collision(self):
        self.assertIn(2, self.run_case(collision=True)["偏差"])

    def test_crossing(self):
        self.assertIn(2, self.run_case(cross=True)["偏差"])

    def test_missing_print_hatch(self):
        self.assertIn(3, self.run_case(ink=False)["偏差"])

    def test_pattern(self):
        self.rules[2]["图案"] = "SOLID"
        self.assertIn(3, self.run_case()["偏差"])

    def test_scale(self):
        self.rules[2]["比例"] = [4, 5]
        self.assertIn(3, self.run_case()["偏差"])

    def test_width(self):
        self.line.dxf.lineweight = 35
        self.assertIn(4, self.run_case()["偏差"])

    def test_layer(self):
        self.doc.layers.get("0").off()
        self.assertEqual([3, 4], self.run_case()["偏差"])

    def test_spacing(self):
        self.other.translate(0, 1, 0)
        self.assertIn(4, self.run_case()["偏差"])

    def test_linetype(self):
        self.rules[3]["线型"] = "DASHED"
        self.assertIn(4, self.run_case()["偏差"])

    def test_print_lines(self):
        self.assertIn(4, self.run_case(dashed=False)["偏差"])

    def test_missing_not_pass(self):
        self.rules[0]["文字"] = "MISSING"
        result = self.run_case(ink=False)
        self.assertTrue(result["未核"])
        self.assertIn(3, result["偏差"])

    def test_empty(self):
        self.rules.clear()
        self.assertTrue(self.run_case()["未核"])

    def test_raster_dashes(self):
        self.rules[3]["横截"] = [[11, 50], [29, 50]]
        self.assertNotIn(4, self.run_case()["偏差"])
        self.assertIn(4, self.run_case(dashed=False)["偏差"])
