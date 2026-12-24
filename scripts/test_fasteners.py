import math
import unittest
from fastener_check import check


class Tests(unittest.TestCase):
    def setUp(self):
        pts = [[4*math.cos(i*.1), 4*math.sin(i*.1), 1.5*i*.1/math.tau] for i in range(200)]
        shape = [[10*math.cos(i*math.pi/3), 10*math.sin(i*math.pi/3)] for i in range(6)]
        self.item = dict(编号="件一", 组="连接", 长度=36, 六角截面=shape, 实测牙深=[.85], 实体回读=True, 牙底采样=[pts])
        self.ref = dict(数量=1, 牙深下限=.7, 牙深上限=.95, 螺距=1.5, 长度=36, 对边=math.sqrt(300), 测量容差=.05)
        self.data = dict(原图={"连接": self.ref}, 实测=[self.item])

    def test_ok(self):
        self.assertFalse(check(self.data))

    def test_rings(self):
        for p in self.item["牙底采样"][0]:
            p[2] = round(p[2]/1.5)*1.5
        self.assertTrue(check(self.data))

    def test_mismatch(self):
        for k, v in dict(对边=20, 端数=2, 旋向=-1, 数量=2, 螺距=2, 长度=40).items():
            self.setUp()
            self.ref[k] = v
            self.assertTrue(check(self.data), k)

    def test_missing(self):
        for k in ("六角截面", "实测牙深", "牙底采样", "实体回读"):
            self.setUp()
            del self.item[k]
            self.assertTrue(check(self.data))
        self.setUp()
        self.data["原图"]["垫圈"] = dict(数量=1, 厚度=2, 测量容差=.05)
        self.assertTrue(check(self.data))


if __name__ == "__main__":
    unittest.main()
