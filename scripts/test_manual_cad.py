import unittest
import ezdxf
from manual_cad import candidates, audit


class ManualCAD(unittest.TestCase):
    def setUp(self):
        doc=ezdxf.new()
        doc.blocks.new("unit").add_mtext("定位销")
        doc.modelspace().add_blockref("unit",(0,0))
        doc.modelspace().add_text("标题")
        self.rows=candidates(doc)
        self.parts=[dict(id=x,zh="定位销",en="Dowel pin") for x in ("L","R")]
        self.plan=dict(parts=self.parts,labels=[p.copy() for p in self.parts],
                       exclude={"标题":"非零件"})

    def test_block(self):
        self.assertEqual(audit(self.rows,self.plan)["实例数"],2)

    def test_missing(self):
        self.plan["labels"].pop()
        with self.assertRaises(ValueError):
            audit(self.rows,self.plan)

    def test_translation(self):
        self.plan["labels"][0]["en"]="Nut"
        with self.assertRaises(ValueError):
            audit(self.rows,self.plan)

    def test_unclassified(self):
        self.plan["exclude"].clear()
        with self.assertRaises(ValueError):
            audit(self.rows,self.plan)
