import unittest
import ezdxf
from oil_gauge import gauge


class OilTest(unittest.TestCase):
    def setUp(self):
        self.d=ezdxf.new(units=4)
        self.edge=lambda a,b:self.d.modelspace().add_line(a,b).dxf.handle
        self.c=dict(安装面=self.edge((0,3),(20,3)),杆边=self.edge((0,8),(30,38)),
                    下刻线=self.edge((6,14),(8,12)),上刻线=self.edge((11,19),(13,17)),
                    油位=[10,15],读数容差=.01,要求隔离套=False,实有隔离套=False,
                    手柄=True,螺纹=True,密封垫=True,局部视图完整=True,
                    尺杆轴向包络=[1,4],邻轮齿宽区间=[[6,18]])

    def test_slope(self):
        r=gauge(self.d,self.c)
        self.assertFalse(r["问题"])
        self.assertAlmostEqual(r["沿杆间距"],5*2**.5)

    def test_same_spacing_wrong_height(self):
        self.c["油位"]=[9,14]
        self.assertEqual(len(gauge(self.d,self.c)["问题"]),2)

    def test_shifted(self):
        self.c["上刻线"]=self.edge((12,19),(14,17))
        self.assertTrue(gauge(self.d,self.c)["问题"])

    def test_selection(self):
        self.c.update(实有隔离套=True,局部视图完整=False,密封垫=False)
        self.assertEqual(len(gauge(self.d,self.c)["问题"]),3)

    def test_overlap(self):
        self.c["邻轮齿宽区间"]=[[4,12]]
        self.assertTrue(gauge(self.d,self.c)["问题"])

    def test_missing(self):
        self.c["螺纹"]=None
        with self.assertRaises(ValueError):
            gauge(self.d,self.c)
