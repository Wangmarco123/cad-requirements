import unittest
import ezdxf
from gear_section import section


class Review(unittest.TestCase):
    def setUp(self):
        self.doc=ezdxf.new(units=4)
        def edge(x,a,b):
            return self.doc.modelspace().add_line((x,b),(x,a)).dxf.handle
        def pair(r,a,b):
            return [edge(-r,a,b),edge(r,a,b)]
        self.gear=dict(名称="试轮",类型="齿轮",轴向="y",齿顶=pair(12,20,30),
            内壁=[edge(-15,0,40)],最小净距=3,结构="整体",左段=pair(5,0,20),
            右段=pair(5,30,50),齿部键=False,独立轮毂孔=False,孔轴配合=False,
            独立齿轮件号=False,齿部键明细=False)
        self.seat=dict(名称="试座",类型="支承",轴向="y",轴颈=pair(5,30,50),
                       内圈孔=pair(5,40,50),要求搭接=10)
        self.edge,self.pair=edge,pair

    def problems(self):
        return section(self.doc,[self.gear,self.seat])["问题"]

    def test_ok(self):
        self.assertEqual(self.problems(),[])

    def test_contact(self):
        for x in (12,-11,14):
            self.gear["内壁"]=[self.edge(x,0,40)]
            self.assertTrue(self.problems())

    def test_seat(self):
        for r,end in [(5,39),(5,49),(4,50)]:
            self.seat["轴颈"]=self.pair(r,30,end)
            self.assertTrue(self.problems())

    def test_integral(self):
        self.gear["齿部键"]=True
        self.gear["齿部键明细"]=True
        self.assertEqual(len(self.problems()),2)
        self.gear["结构"]="分体"
        self.assertFalse(self.problems())

    def test_gap(self):
        self.gear["右段"]=self.pair(5,31,50)
        self.assertTrue(self.problems())

    def test_short_wall(self):
        self.gear["内壁"]=[self.edge(-15,22,24)]
        with self.assertRaises(ValueError):
            self.problems()
