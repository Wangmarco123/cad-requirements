import unittest
import numpy as np
import cv2
from compound_motion import simulate, geneva, pi, position
from mechanism_scan import classify


def sample():
    return dict(转速=60, 输入圈数=8, 每圈步数=360, 要求净距=1,
                固定={"O":[0,0],"D":[60,0],"H":[140,0]},
                链=[["齿轮","G","输入","O","D",20,40],
                   ["槽轮","W","G","D","H",4,3,7,22,10],
                   ["曲柄","A","输入","O",10,0],
                   ["双杆","B","A","D",55,35,1],
                   ["滑块","C","B","D","x",1,70],
                   ["偏心凸轮","P","A","O","y",1,20,5]],
                包络={"盘":["A","A",20,0,5],"杆":["B","C",3,8,12]},配合=[])


class TestCompound(unittest.TestCase):
    def test_cycle(self):
        result = simulate(sample())
        self.assertFalse(result["问题"])
        self.assertAlmostEqual(result["帧"][-1][2]["W"],360)
        self.assertAlmostEqual(position(sample(),pi/2)[0]["P"].imag,35)

    def test_collision(self):
        s = sample()
        s["包络"]["障碍"] = ["O","O",2,1,3]
        self.assertTrue(simulate(s)["问题"])
        s["输入圈数"] = 2
        with self.assertRaises(ValueError):
            simulate(s)

    def test_stop(self):
        self.assertEqual(geneva(pi,4,80,3,7,22,10),(-pi/4,False))
        with self.assertRaises(ValueError):
            geneva(0,4,80,4,7,22,10)
        s = sample()
        s["固定"]["D"][0] = 61
        with self.assertRaises(ValueError):
            simulate(s)

    def test_features(self):
        gray = np.full((260,400),255,np.uint8)
        pts = [(50,60,35),(120,60,35),(62,60,6),(222,60,35)]
        for x in range(40,350,90):
            pts.append((x,200,5))
        for x,y,r in pts:
            cv2.circle(gray,(x,y),r,0,2)
        cv2.line(gray,(40,200),(310,200),0,2)
        for i in range(4):
            a = i*pi/2
            for t in (-5,5):
                for r in range(14,36):
                    gray[round(60+r*np.sin(a)+t*np.cos(a)),round(222+r*np.cos(a)-t*np.sin(a))] = 0
        labels = {o["候选类型"] for o in classify(gray,[dict(x=x,y=y,r=r) for x,y,r in pts])}
        self.assertEqual(labels,{"外啮合齿轮","间歇槽轮","多杆机构","偏心盘凸轮"})


if __name__ == "__main__":
    unittest.main()
