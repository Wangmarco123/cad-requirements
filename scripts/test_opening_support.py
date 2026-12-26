import unittest
import ezdxf
from opening_support import inspect


class Check(unittest.TestCase):
    def setUp(self):
        self.d = ezdxf.new(units=4)
        self.m = self.d.modelspace()

    def arc(self, x):
        self.m.add_arc((x, 100), 800, 0, 90, dxfattribs={"layer": "DOOR"})

    def wall(self):
        self.m.add_lwpolyline([(0,0),(200,0),(200,5000),(0,5000)], close=True,
                              dxfattribs={"layer":"墙"})

    def test_empty(self):
        self.arc(0)
        self.assertIsNone(inspect(self.d)["线索"][0]["间距毫米"])

    def test_edge(self):
        self.wall()
        self.arc(380)
        self.arc(381)
        self.assertEqual(len(inspect(self.d)["线索"]), 1)

    def test_column(self):
        self.arc(0)
        self.m.add_circle((0,100), 300, dxfattribs={"layer":"柱"})
        self.assertFalse(inspect(self.d)["线索"])

    def test_axis(self):
        self.arc(0)
        self.m.add_line((0,0),(0,500),dxfattribs={"layer":"AXIS"})
        self.assertTrue(inspect(self.d)["线索"])

    def test_stair(self):
        self.wall()
        for x in [0, 10, 50]:
            self.m.add_line((-800,50),(x,50),dxfattribs={"layer":"STAIR"})
        self.assertEqual(len(inspect(self.d)["线索"]), 1)

    def test_units(self):
        self.assertRaises(ValueError, inspect, self.d, mm=0)

    def test_room(self):
        self.m.add_lwpolyline([(0,0),(3000,0),(3000,5000),(0,5000)],close=True,
                              dxfattribs={"layer":"墙"})
        self.m.add_line((0,50),(500,50),dxfattribs={"layer":"STAIR"})
        self.assertFalse(inspect(self.d)["线索"])

    def test_block(self):
        self.d.blocks.new("test")
        self.m.add_blockref("test",(0,0))
        self.assertEqual(inspect(self.d)["未展开"], {"INSERT":1})


if __name__ == "__main__":
    unittest.main()
