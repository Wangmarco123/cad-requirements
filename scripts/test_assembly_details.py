import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from assembly_details import check


class Details(unittest.TestCase):
    def test_evidence(self):
        with TemporaryDirectory() as d:
            def file(n):
                b = n.encode()
                Path(d, n).write_bytes(b)
                return dict(文件=n, 摘要=hashlib.sha256(b).hexdigest())
            item = dict(项目="吊耳", 数量=2, 模型=file("shape"), 证据=[file("section")], 几何依据="轮廓")
            ref = dict(**file("ref"), 未加载=1, 规格冲突=True)
            data = dict(原图=[file("drawing")], 图面项目={"吊耳": dict(类别="整体特征", 视图位置="左视", 数量=2)},
                        回读=[item], 参考装配=[ref])
            self.assertEqual(len(check(data, d)), 2)
            ref.update(替代核对依据="原图", 采用原图依据="标注")
            self.assertFalse(check(data, d))
            data["图面项目"]["轴承"] = dict(类别="标准件", 视图位置="剖面", 数量=1, 内部构成={"滚珠": 9})
            self.assertTrue(check(data, d))
            data["回读"].append(dict(item, 项目="轴承", 数量=1))
            self.assertTrue(check(data, d))
            data["回读"][1]["内部构成"] = {"滚珠": 9}
            self.assertFalse(check(data, d))
            Path(d, "shape").write_bytes(b"new")
            self.assertTrue(check(data, d))


if __name__ == "__main__":
    unittest.main()
