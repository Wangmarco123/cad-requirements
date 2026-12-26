import unittest
import ezdxf
from architectural_zones import inspect_zones


class Zones(unittest.TestCase):
    def setUp(self):
        self.d = ezdxf.new()
        self.z = dict(编号="A", 依据="原图", 范围=[0, 0, 10, 10],
                      图层组=[dict(层=["梯"], 最少=1), dict(层=["车位"], 最多=0)])

    def run_zone(self):
        return inspect_zones(self.d, [self.z])

    def test_missing(self):
        self.assertTrue(self.run_zone()[0]["数量异常"])

    def test_crossing(self):
        self.d.modelspace().add_line((-1, 5), (12, 5), dxfattribs=dict(layer="车位"))
        self.assertTrue(self.run_zone()[1]["数量异常"])

    def test_tangent(self):
        self.d.modelspace().add_line((0, 0), (10, 0), dxfattribs=dict(layer="车位"))
        self.assertFalse(self.run_zone()[1]["数量异常"])

    def test_match(self):
        self.d.modelspace().add_line((2, 2), (8, 2), dxfattribs=dict(layer="梯"))
        self.assertFalse(self.run_zone()[0]["数量异常"])

    def test_block(self):
        self.d.modelspace().add_blockref("A", (2, 1))
        self.assertTrue(self.run_zone()[0]["未展开"])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            inspect_zones(self.d, [self.z, self.z])

    def test_bounds(self):
        self.z["范围"][0] = float("nan")
        with self.assertRaises(ValueError):
            self.run_zone()

    def test_inverted(self):
        self.z["图层组"][0]["最多"] = 0
        with self.assertRaises(ValueError):
            self.run_zone()


if __name__ == "__main__":
    unittest.main()
