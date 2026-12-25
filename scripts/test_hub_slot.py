import math
import unittest
import ezdxf
from hub_slot import check


class HubTest(unittest.TestCase):
    def sample(self, defect="", a=1):
        d=ezdxf.new()
        m=d.modelspace()
        d.layers.add("cut")
        for R in sorted({15,15+a}):
            t=math.degrees(math.asin(4/R))
            m.add_arc((80,0),R,90+t,450-t)
        if defect=="circle":
            m.add_circle((80,0),15+a)
        y=math.sqrt(209)
        z=math.sqrt((15+a)**2-16)
        m.add_lwpolyline([(76,y),(76,18),(84,18),(84,y)])
        m.add_line((-16,18),(16,18))
        m.add_line((-16+a,y),(16-a,y))
        for s in [-1,1]:
            m.add_line((16*s,z),(16*s,17 if defect=="gap" else 18))
            if a:
                m.add_line((16*s,z),((16-a)*s,y))
        h=15 if defect=="fill" else 18
        m.add_hatch(dxfattribs={"layer":"cut"}).paths.add_polyline_path(
            [(-16,h),(16,h),(16,22),(-16,22)],is_closed=True)
        return check(d,end=(80,0),section=(0,0),diameter=30,width=8,
                     depth=3,length=32,chamfer=a,outline="0",hatch="cut")

    def test_hub(self):
        self.assertEqual(self.sample(),[])
        self.assertEqual(self.sample(a=0),[])
        for name in ["circle","gap","fill"]:
            self.assertTrue(self.sample(name),name)


if __name__=="__main__":
    unittest.main()
