import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import ezdxf
from ezdxf.math import Matrix44

from ledger import run
from release import release
from setting_out import audit, required
from setting_sample import sample


class SettingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan, self.path = sample(self.root)
        self.rows = self.plan["实物"]

    def errors(self):
        return audit(self.plan,self.path)["偏差"]

    def test_route(self):
        self.assertFalse(required({"专业":"04","要求":"道路中线放样"}))
        self.assertTrue(required({"专业":"02","要求":"CAD放线图"}))
        self.assertTrue(required({"要求":"装修一米线"}))

    def test_rotated(self):
        doc = ezdxf.readfile(self.path)
        for e in doc.modelspace():
            e.transform(Matrix44.z_rotate(0.72))
        doc.saveas(self.path)
        self.assertFalse(self.errors())

    def test_boundary(self):
        self.rows[0]["定位"] += 0.1
        self.assertFalse(self.errors())
        self.rows[0]["定位"] += 0.001
        self.assertTrue(self.errors())

    def test_errors(self):
        for n,k,v in [(0,"覆盖",[-600,3000]),(1,"方向",-1),(2,"缝宽",3),(-1,"地坪",-30),(4,"Y",12)]:
            with self.subTest(k=k):
                old=self.rows[n][k]
                self.rows[n][k]=v
                self.assertTrue(self.errors())
                self.rows[n][k]=old
        self.plan["关联"][0]["偏X"]=0
        self.plan["关联"][1]["最小中心距"]=651
        self.assertEqual(len(self.errors()),2)

    def test_missing(self):
        self.plan["全查图层"]=["FX-ELEC"]
        self.assertFalse(self.errors())
        self.rows.pop(4)
        self.plan["关联"].pop(0)
        with self.assertRaisesRegex(ValueError,"漏查"):
            self.errors()

    def test_invalid(self):
        for v in [False,-1,float("inf"),float("nan")]:
            self.plan["容差"]=v
            with self.assertRaises(ValueError):
                self.errors()

    def test_skew(self):
        doc=ezdxf.readfile(self.path)
        doc.entitydb[self.plan["图区"]["顶"]["Y"]].dxf.end=(6001,3000)
        doc.saveas(self.path)
        self.assertTrue(self.errors())

    def test_gate(self):
        root=self.root
        stage=root/"stage"
        stage.mkdir()
        f=stage/"mock.txt"
        f.write_bytes(b"test")
        digest=hashlib.sha256(f.read_bytes()).hexdigest()
        req=dict(编号="R",来源="模拟",要求="装修一米线",对象=["图"],放线计划={"图":self.plan})
        (root/"R0001.json").write_text(json.dumps(dict(来源=["模拟"],新增=[req],变更={})),encoding="utf8")
        stream=io.StringIO()
        with contextlib.redirect_stdout(stream):
            run(root,"plan")
        detail=dict(交付摘要=digest,对象="图",回读=str(self.path),报告=audit(self.plan,self.path),
                    转换记录="模拟转换",源图逐项="测试1",轴网传递="测试2",标注与打印="测试3",跨图核对="测试4",未覆盖处置="测试5")
        row=dict(状态="通过",文件=str(f),摘要=digest,位置="测试",证据="合成",放线复核=detail)
        data=dict(版本=json.loads(stream.getvalue())["版本"],用途="final",核对={"R":{"图":row}})
        def gate(mode):
            data["用途"]=mode
            (root/"R0001.复核.json").write_text(json.dumps(data),encoding="utf8")
            release(mode,root,stage)
        gate("final")
        detail["报告"]["实测"].pop()
        for mode in ("preview","final"):
            with self.assertRaisesRegex(ValueError,"报告过期"):
                gate(mode)


if __name__=="__main__":
    unittest.main()
