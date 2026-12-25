import unittest

import ezdxf
from architectural_joins import scan


class Joins(unittest.TestCase):
    def setUp(self):
        self.d = ezdxf.new(units=4)
        self.m = self.d.modelspace()

    def line(self, p, q, layer="WALL"):
        return self.m.add_line(p, q, dxfattribs={"layer": layer})

    def cap(self, gap=75, unit=1):
        self.m.add_lwpolyline([(x/unit,y/unit) for x,y in
                              [(0,0),(1500,0),(1500,200),(0,200)]],
                             close=True, dxfattribs={"layer":"WALL"})
        x = (1500+gap)/unit
        self.line((x,-1),(x,300/unit),"COLUMN")

    def test_closed_short_wall(self):
        self.cap()
        r = scan(self.d)["线索"]
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["另一间距毫米"],75)

    def test_touching(self):
        self.cap(0)
        self.assertFalse(scan(self.d)["线索"])

    def test_door(self):
        self.cap(400)
        self.m.add_arc((1500,0),300,0,90,dxfattribs={"layer":"DOOR"})
        self.assertFalse(scan(self.d)["线索"])

    def test_separate_lines(self):
        for y in [0,200]:
            self.line((0,y),(1500,y))
        self.line((1500,0),(1500,200))
        self.line((1550,-1),(1550,250),"CURTAIN")
        self.assertEqual(scan(self.d)["线索"][0]["另一间距毫米"],50)

    def test_metres(self):
        self.d.units=6
        self.cap(100,1000)
        self.assertEqual(scan(self.d)["线索"][0]["实测毫米"],100)

    def test_threshold(self):
        self.cap(1)
        self.assertFalse(scan(self.d)["线索"])

    def test_partial_overlap(self):
        self.line((0,0),(400,0))
        self.line((600,0),(300,0))
        self.line((0,0),(600,0),"WINDOW")
        self.assertEqual([x["实测毫米"] for x in scan(self.d)["线索"]],[100])

    def test_corner(self):
        self.line((0,0),(100,0))
        self.line((110,-100),(110,100))
        self.assertEqual(scan(self.d)["线索"][0]["实测毫米"],10)

    def test_unknown_unit(self):
        self.d.units=0
        with self.assertRaises(ValueError):
            scan(self.d)
        with self.assertRaises(ValueError):
            scan(self.d,mm=1,reach=float("inf"))

    def test_unmapped(self):
        self.line((0,0),(0,500),"分隔")
        self.m.add_blockref("unit",(0,0))
        self.assertEqual(scan(self.d)["未展开"],{"未展开块":1})
        self.assertEqual(scan(self.d,layers={"wall":["分隔"]})["实测图元数"],1)


if __name__ == "__main__":
    unittest.main()
