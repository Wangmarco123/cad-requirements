import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import pymupdf
from reducer74 import audit, recognize


def sample():
    def support(z,mode):
        return dict(位置=z,轴承=[25,52,15],轴颈=25,座孔=52,形式=mode,
                    内圈=["肩","锁母"],外圈=["孔肩","端盖"],腔宽=15 if mode=="固定" else 17)
    shaft={i:dict(横坐标=x,轴身包络=24,段长=[50,50],总长=100,热伸长=.4,
                  支承=[support(-40,"固定"),support(40,"游动")]) for i,x in zip("ABC",(0,72,144))}
    gear={k:dict(轴=i,齿数=z,模数=2,压力角=20,角=[0,0,0],标准无变位=True,旋向="直",
                 外径=2*z+4,区间=[-25,-5] if k in "ab" else [5,25])
          for k,i,z in zip("abcd","ABBC",(24,48,24,48))}
    h,b=[25,0,.02],[25,.002,.015]
    return dict(轴=shaft,轮=gear,级=[["a","b"],["c","d"]],底隙=10,内底深=65,
                配合=[["齿座",h,b,h.copy(),b.copy(),-.015,.018]])


class TestReducer74(unittest.TestCase):
    def test_fit(self):
        q=sample()
        self.assertEqual(audit(q)["问题"],[])
        q["配合"][0][1][2]=.03
        self.assertEqual(len(audit(q)["问题"]),2)

    def test_bearing(self):
        q=sample()
        q["轴"]["A"]["支承"][1].update(轴颈=24,腔宽=15,内圈=[])
        self.assertEqual(len(audit(q)["问题"]),3)

    def test_mesh(self):
        q=sample()
        q["轮"]["d"].update(旋向="左",区间=[-25,-5])
        self.assertGreaterEqual(len(audit(q)["问题"]),3)
        q["轴"]["B"]["横坐标"]=71
        self.assertTrue(any("轴距" in x for x in audit(q)["问题"]))

    def test_hub(self):
        from reducer74 import spans
        import ezdxf
        doc = ezdxf.new(units=4)
        m = doc.modelspace()
        a = m.add_line((-21,0),(-21,10)).dxf.handle
        b = m.add_lwpolyline([(21,0),(21,10)]).dxf.handle
        rows = [["轮毂","x",[a,0],[b,0],84,.01]]
        self.assertFalse(spans(doc,rows)["轮毂"]["符合"])
        rows[0][4] = 42
        self.assertTrue(spans(doc,rows)["轮毂"]["符合"])
        rows[0][2][1] = -1
        with self.assertRaises(ValueError):
            spans(doc,rows)

    def test_outline(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.pdf"
            with pymupdf.open() as doc:
                doc.new_page().draw_circle((50,50),10)
                doc.save(p)
            def mock(a,**kwargs):
                return [([], "42", .95)],0
            r=recognize(p,[[1,"尺寸",[0,0,.2,.2],90]],mock)
            self.assertTrue(r[0]["须复读"])
            self.assertEqual(r[0]["候选"][0][0],"42")


if __name__=="__main__":
    unittest.main()
