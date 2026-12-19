"""仅使用合成测试图。"""
import unittest
import tempfile
from pathlib import Path
import ezdxf
import pymupdf
import actual_dims as ad
import screen


class ActualDimensions(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(ad.required({"要求":"坐标全换成那个实际的尺寸"}))
        self.assertTrue(ad.required({"要求":"孔槽定位","标注方式":"实际尺寸"}))
        self.assertFalse(ad.required({"要求":"施工图保留测量坐标表"}))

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
