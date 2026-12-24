import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from arm_audit import applies, plan


def sample():
    return dict(编号="A", 来源="模拟", 要求="机械臂运动规划", 对象=["汇编"],
        机械臂计划=dict(来源位置="合成表", 选行="B", 参数表={"B":[100,80,180,50,1]},
            设计值=[100,80,180,50,1],
            图量=dict(最低A0=1.5, 图纸=[
                dict(图号="S", 图幅="A0", 类别="装配", 对象="汇编"),
                dict(图号="P", 图幅="A1", 类别="零件", 对象="汇编")]),
            载荷=dict(水平力臂=100, 附加同向力矩=0, 系数=1, 肩轴可用力矩=0.981),
            轨迹=dict(位置允差=0.01, 限位=[[-90,90,90]]*3, 采样=[
                dict(秒=0, 角度=[0,0,0], 肘点=[100,0,50], 腕点=[180,0,50], 逆解目标=[180,0,50]),
                dict(秒=1, 角度=[90,0,90], 肘点=[0,100,50], 腕点=[0,100,130], 逆解目标=[0,100,130])])))


class Arm(unittest.TestCase):
    def test_routes(self):
        self.assertTrue(applies(dict(要求="DOBOT智能装备综合设计")))
        self.assertFalse(applies(dict(要求="机械臂支座局部复绘")))
        self.assertFalse(applies(dict(要求="移动底盘运动规划")))

    def test_bad(self):
        for change in [
            lambda d: d["设计值"].__setitem__(0, 99),
            lambda d: d["图量"]["图纸"][1].update(图号="s"),
            lambda d: d["图量"]["图纸"][1].update(图幅="A2"),
            lambda d: d["载荷"].update(肩轴可用力矩=0.98),
            lambda d: d["载荷"].update(系数=True),
            lambda d: d["轨迹"].update(位置允差=float("inf")),
            lambda d: d["轨迹"]["采样"][1].update(秒=0.9),
            lambda d: d["轨迹"]["采样"][1].update(角度=[91,0,90]),
            lambda d: d["轨迹"]["采样"][1].update(肘点=[100,0,50]),
            lambda d: d["轨迹"]["采样"][1].update(逆解目标=[0,100,131]),
        ]:
            a = sample()
            change(a["机械臂计划"])
            with self.assertRaises(ValueError):
                plan(a)

    def test_offset(self):
        a = sample()
        d = a["机械臂计划"]
        d["设计值"][2] = d["参数表"]["B"][2] = 170
        with self.assertRaises(ValueError):
            plan(a)
        d["臂展差异依据"] = "限位内指定工作距离"
        self.assertEqual(plan(a)["折合A0"], 1.5)

    def test_release(self):
        a = sample()
        scripts = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            stage = root/"stage"
            stage.mkdir()
            file = stage/"sample.txt"
            file.write_bytes(b"sample")
            (root/"R0001.json").write_text(json.dumps(dict(来源=["模拟"], 新增=[a], 变更={})))
            cmd = [sys.executable, "-B", "-X", "utf8"]
            version = json.loads(subprocess.check_output(cmd+[str(scripts/"ledger.py"),temp,"plan"]))["版本"]
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            proof = dict(摘要=digest, 实查位置="模拟", 回读=plan(a), 证据=dict(图量="清单", 轨迹="记录", 载荷="算例"))
            row = dict(文件=str(file), 摘要=digest, 状态="通过", 位置="汇编", 证据="模拟", 机械臂复核=proof)

            def run():
                data = dict(用途="final", 版本=version, 核对={"A":{"汇编":row}})
                (root/"R0001.复核.json").write_text(json.dumps(data))
                return subprocess.run(cmd+[str(scripts/"release.py"),"final",temp,str(stage)],
                                      capture_output=True, encoding="utf8")
            good = run()
            self.assertEqual(good.returncode, 0, good.stderr)
            proof["摘要"] = "old"
            self.assertIn("机械臂版本不符", run().stderr)
            del row["机械臂复核"]
            self.assertNotEqual(run().returncode, 0)


if __name__ == "__main__":
    unittest.main()
