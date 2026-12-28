import unittest
import tempfile
from pathlib import Path
import ezdxf
from shapely.geometry import box
from residential_finish import CATALOG,place,intervals,build_up,clearance


class Finish(unittest.TestCase):
    def test_blocks(self):
        doc=ezdxf.new("R2010",units=4)
        m=doc.modelspace()
        for i,kind in enumerate(CATALOG):
            opts={"窗扇":{"框宽":40,"分格":3},"栏杆":{"边距":60,"最大间距":90}}.get(kind,{})
            a=place(m,kind,(3000*i,0),1200,900,**opts)
            b=place(m,kind,(3000*i,2400),1200,900,90,**opts)
            self.assertEqual(a.dxf.name,b.dxf.name)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"blocks.dxf"
            doc.saveas(path)
            d=ezdxf.readfile(path)
            self.assertFalse(d.audit().has_errors)
            self.assertEqual(len(d.modelspace().query("INSERT")),2*len(CATALOG))
        with self.assertRaises(ValueError):
            place(m,"窗扇",(0,0),600,800,框宽=160,分格=3)

    def test_visibility(self):
        self.assertEqual(list(intervals(0,50,[(-1,2),(6,17),(12,20),(25,30)])),
                         [(2,6),(20,25),(30,50)])
        self.assertEqual(list(intervals(0,50,[(0,51)])),[])

    def test_sweep(self):
        q=box(0,0,5000,4000)
        seat=("椅",2500,500,500,400,90)
        self.assertFalse(clearance(q,[seat],[(0,0,0,90,1000)]))
        self.assertEqual(len(clearance(q,[seat,("柜",2000,500,1100,300,0),
                           ("盆",0,0,400,600,0)],[(0,0,90,-90,1200)])),2)
        self.assertTrue(clearance(q,[("椅",0,0,500,400,90)],[]))

    def test_layers(self):
        layers=[("板",145,"剖"),("卷材",4,"防水"),("面层",65,"框")]
        cmds,a=build_up(layers,900,370,25)
        self.assertEqual(cmds[-1][-1],[925,584])
        self.assertEqual(a[1][2],147)
        with self.assertRaises(ValueError):
            build_up(layers[:1],900,370,25)


if __name__=="__main__":
    unittest.main()
