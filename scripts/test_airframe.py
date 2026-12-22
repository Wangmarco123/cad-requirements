"""Synthetic assembly evidence, independent of installed CAD software."""
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from airframe import verify, check_step, transform, sha256

IDENTITY = [1,0,0,0,1,0,0,0,1,0,0,0]


class Frame(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve()
        self.plan = {"实例":{"block.1":"block.CATPart"}, "工具通道":["上","下"],
                     "取件位置":["初始","脱离"], "步骤":["草图","实体"]}
        self.row = self.record("top.CATProduct")
        self.obs = {"实例":{"block.1":dict(self.record("block.CATPart"), 变换=IDENTITY)},
                    "工具通道":{"上":0,"下":1e-6}, "取件位置":{"初始":0,"脱离":0},
                    "交换模型":self.record("model.stp"), "步骤":{}}
        for i, name in enumerate(self.plan["步骤"]):
            path = self.base / (str(i)+".png")
            Image.new("RGB",(24,24),(i,0,0)).save(path)
            self.obs["步骤"][name] = dict(self.record(path.name), 来源="复现")
        for key in ("定位与释放","压紧与支承","临时紧固","剖视与图签","验证范围"):
            self.obs[key] = "合成样例的人工检查字段"
        self.row["型架复核"] = self.obs

    def record(self, name):
        p = self.base / name
        if not p.exists():
            p.write_bytes(b"ISO-10303-21;DATA;ENDSEC;END-ISO-10303-21;")
        return {"文件":str(p), "摘要":sha256(p.read_bytes()).hexdigest()}

    def test_normal(self):
        verify(self.plan, self.row)
        transform([0,1,0,-1,0,0,0,0,1,1,2,3])

    def test_instance(self):
        self.obs["实例"].clear()
        self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_changed(self):
        (self.base/"block.CATPart").write_bytes(b"changed")
        self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_external(self):
        with tempfile.TemporaryDirectory() as d:
            self.obs["实例"]["block.1"].update(self.record(str(Path(d).resolve()/"block.CATPart")))
            self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_bad_rotation(self):
        for index, val in [(3,1),(8,-1),(9,float("nan")),(10,False)]:
            t = IDENTITY.copy()
            t[index] = val
            self.assertRaises(ValueError, transform, t)

    def test_tool(self):
        for val in (-1,True,1.01e-6,float("inf")):
            self.obs["工具通道"]["下"] = val
            self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_missing(self):
        del self.obs["取件位置"]["脱离"]
        self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_duplicate(self):
        self.obs["步骤"]["草图"] = self.obs["步骤"]["实体"]
        self.assertRaises(ValueError, verify, self.plan, self.row)

    def test_step(self):
        p = self.base/"model.stp"
        p.write_bytes(b"/*(INF.)*/ #2=PRODUCT('part,NaN','INF',(),());")
        check_step(p)
        for token in [b"-NaN.",b"INF.",b"-1.#IND",b"nan(ind)"]:
            p.write_bytes(b"(1., "+token+b",2.)")
            self.assertRaises(ValueError, check_step, p)


if __name__ == "__main__":
    unittest.main()
