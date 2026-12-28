import unittest
import ezdxf
from residential_joint import insert,opening,PARTS

class TestJoint(unittest.TestCase):
    def test_parts(self):
        doc=ezdxf.new()
        m=doc.modelspace()
        for i,k in enumerate(PARTS):
            a=insert(m,k,(i*50,0),20,20)
            b=insert(m,k,(i*50,40),20,20,90,mirror=True)
            self.assertEqual(a.dxf.name,b.dxf.name)
            self.assertTrue(list(b.virtual_entities()))
        self.assertEqual(len(set(e.dxf.name for e in m)),len(PARTS))
        self.assertFalse(doc.audit().errors)

    def test_bad_part(self):
        m=ezdxf.new().modelspace()
        for k,w in [("背衬棒",3),("压条",0),("锚栓",float("nan")),("无",4)]:
            with self.assertRaises(ValueError):
                insert(m,k,(0,0),w,4)

    def test_opening(self):
        s={"W":(900,800)}
        self.assertEqual(opening("W",s,900,800,(10,20,20,10)),(870,770))
        for w,g in [(910,[0]*4),(900,[500]*4),(900,[-1]*4),(900,[])]:
            with self.assertRaises(ValueError):
                opening("W",s,w,800,g)

if __name__=="__main__":
    unittest.main()
