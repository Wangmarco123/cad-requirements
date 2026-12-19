"""仅使用合成测试图。"""
import unittest
import tempfile
from pathlib import Path
import ezdxf
import pymupdf
import actual_dims as ad
import screen


class ActualDimensions(unittest.TestCase):
    def test_pairs(self):
        self.assertTrue(ad.signals(["(2,5)→(6,7)"]))
        self.assertTrue(ad.signals(["P1=(2,5)"]))
        doc=ezdxf.new()
        doc.modelspace().add_blockref("MISSING",(0,0))
        self.assertIn("未展开",str(list(ad.layout_signals(doc.modelspace()))))
        self.assertTrue(ad.signals(["P1（-2，4.5）"]))
        self.assertTrue(ad.signals(["(2,5)", "(6,7)"]))
        self.assertFalse(ad.signals(["4×Ø8", "Ra 1.6", "R3", "2×45°", "(12)"]))
        self.assertTrue(ad.required({"要求":"画图不要用坐标全部换成实际尺寸"}))

    def test_nested(self):
        doc=ezdxf.new()
        inner=doc.blocks.new("DETAIL")
        inner.add_text("孔心坐标")
        inner.add_ordinate_x_dim(feature_location=(3,4),offset=(0,8))
        outer=doc.blocks.new("VIEW")
        outer.add_blockref("DETAIL",(0,0))
        space=doc.modelspace()
        self.assertFalse(list(ad.layout_signals(space)))
        ref=space.add_blockref("VIEW",(10,10))
        self.assertEqual(len(list(ad.layout_signals(space))),2)
        ref.dxf.invisible=1
        self.assertFalse(list(ad.layout_signals(space)))

    def test_native(self):
        doc=ezdxf.new(setup=True)
        space=doc.modelspace()
        space.add_linear_dim(base=(0,8),p1=(0,0),p2=(18,0)).render()
        space.add_diameter_dim(center=(6,2),radius=2,angle=45).render()
        self.assertFalse(list(ad.layout_signals(space)))

    def test_short_request(self):
        for text in ("不要用坐标","绘图不准使用坐标。","不要采用坐标替代尺寸"):
            self.assertTrue(ad.required({"要求":text}))
        self.assertFalse(ad.required({"要求":"不要用坐标系转换工具"}))

    def test_scope(self):
        self.assertTrue(ad.required({"要求":"坐标全换成那个实际的尺寸"}))
        self.assertTrue(ad.required({"要求":"孔槽定位","标注方式":"实际尺寸"}))
        self.assertFalse(ad.required({"要求":"施工图保留测量坐标表"}))

    def test_direct_request(self):
        for text in ["画图不要用坐标","不用坐标","全部换成实际尺寸","统一实际尺寸","禁止使用坐标"]:
            self.assertTrue(ad.required({"要求":text}),text)
        for text in ["不要用坐标系旋转","保留工程坐标","放样坐标表"]:
            self.assertFalse(ad.required({"要求":text}),text)

    def test_point_pairs(self):
        for text in ["P1（-3.5，20）","孔心(10,15)","(20;30)"]:
            self.assertTrue(ad.signals([text]),text)
        self.assertFalse(ad.signals(["4×Ø8","45°","C2","X轴","(20)","Ø6H7"]))

    def test_decimal_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"a.dxf"
            doc=ezdxf.new()
            doc.modelspace().add_text("(12,5)")
            doc.saveas(p)
            self.assertTrue(any("括号" in h for h in ad.review(p,{})))
            proof={"实际尺寸复核":{"逗号小数核实":"主视右侧(12,5)复测长度12.5毫米"}}
            self.assertFalse(any("括号" in h for h in ad.review(p,proof)))
            doc.modelspace().add_text("P1(12,5)")
            doc.saveas(p)
            self.assertTrue(any("二维" in h for h in ad.review(p,proof)))

    def test_nested_block(self):
        doc=ezdxf.new()
        a=doc.blocks.new("A")
        a.add_ordinate_y_dim(feature_location=(4,8),offset=(1,3))
        b=doc.blocks.new("B")
        b.add_blockref("A",(0,0))
        m=doc.modelspace()
        self.assertFalse(list(ad.layout_signals(m)))
        m.add_blockref("B",(1,2))
        self.assertTrue(any("坐标标注" in h for h in ad.layout_signals(m)))

    def test_table(self):
        for cells in (["弧段三点坐标"], ["孔位坐标"], ["X","Y"], ["X / Y / Z"],
                      ["X=-2.0","Y=10"], ["(2，3，4)"], ["轴段端点","坐标"]):
            self.assertTrue(ad.signals(cells),cells)
        self.assertFalse(ad.signals(["4XØ8","R5","45°","C1","总长 35","X轴"]))

    def test_dxf(self):
        doc=ezdxf.new()
        space=doc.modelspace()
        space.add_mtext("孔位坐标表")
        space.add_ordinate_x_dim(feature_location=(1,2),offset=(0,5))
        hits=list(ad.layout_signals(space))
        self.assertEqual(len(hits),2,hits)
        hidden=doc.layers.add("INTERNAL")
        hidden.off()
        for entity in space:
            entity.dxf.layer="INTERNAL"
        self.assertFalse(list(ad.layout_signals(space)))

    def test_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sample.pdf"
            with pymupdf.open() as d:
                d.new_page().insert_text((50,50),"X / Y / Z")
                d.save(path)
            self.assertTrue(any("表头" in x for x in screen.drawing_pdf(path)))
            self.assertTrue(any("表头" in x for x in ad.review(path,{})))

    def test_ledger_blocks_residual(self):
        import json, ledger, io, contextlib, hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            pdf=root/"part.pdf"
            with pymupdf.open() as d:
                d.new_page().insert_text((20,50),"X / Y / Z")
                d.save(pdf)
            req=root/"R0001.json"
            req.write_text(json.dumps({"来源":["a"],"新增":[{"来源":"a","编号":"C",
                "要求":"坐标改成实际尺寸","对象":["part"]}],"变更":{}}))
            row={"文件":str(pdf),"摘要":ledger.sha(pdf),"状态":"通过","证据":"视图","位置":"左上"}
            (root/"R0001.复核.json").write_text(json.dumps({
                "版本":hashlib.sha256(ledger.sha(req).encode()).hexdigest(),
                "核对":{"C":{"part":row}}}))
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaisesRegex(ValueError,"表头"):
                ledger.run(root,"verify")

    def test_proof(self):
        p=Path("test.dwg")
        self.assertEqual(len(ad.review(p,{})),3)
        proof={"统一基准":"左端及底面","逐特征实测与图面尺寸":"主视孔中心距左端20、底面10，直径6通孔",
               "坐标清除及打印复查":"原生回读与打印图逐项比对，已移除孔位表"}
        self.assertFalse(ad.review(p,{"实际尺寸复核":proof}))


if __name__=="__main__":
    unittest.main()
