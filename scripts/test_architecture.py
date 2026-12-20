import tempfile
import unittest
from pathlib import Path
from fractions import Fraction as F
import dispatch
from stair_check import check


class Architectural(unittest.TestCase):
    def test_routing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.png"
            path.touch()
            for brief in ("底层平面图", "楼梯详图", "墙身剖面图", "门窗详图"):
                self.assertIn(dispatch.CAD, dispatch.run(path, brief))

    def test_fractional(self):
        self.assertEqual(check(3100, 18, 260, [(10, 2340, 1722), (8, 1820, 3100)]), [])
        self.assertTrue(check(3100, 18, 260, [(10, 2340, 1720), (8, 1820, 3100)]))

    def test_projection(self):
        self.assertTrue(check(3200, 20, 280, [(20, 5600, 3200)]))

    def test_missing_run(self):
        self.assertTrue(check(3200, 20, 280, [(10, 2520, 1600)]))

    def test_baseline(self):
        self.assertFalse(check(3101, 20, 280, [(10, 2520, -1551), (10, 2520, 0)], -3101))
        self.assertFalse(check(3101, 20, 280, [(10, 2520, F("1550.5")), (10, 2520, 3101)], digits=1))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            check(3200, 20, 280, [(0, 0, 0)])

    def test_links(self):
        root = Path(__file__).resolve().parents[1]
        doc = (root / "references/02-建筑装修.md").read_text("utf8")
        for standard in ("GB/T 50001-2017", "GB/T 50104-2010"):
            self.assertIn(standard, doc)
            self.assertIn(standard, (root / "SKILL.md").read_text("utf8"))


if __name__ == "__main__":
    unittest.main()
