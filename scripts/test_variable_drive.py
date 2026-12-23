import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import drive_plot
import machine_tool

ROOT = Path(__file__).resolve().parents[1]


class Variable(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = self.root/"stage"
        self.stage.mkdir()
        data = json.loads((ROOT/"examples/variable_drive.json").read_text(encoding="utf8"))
        self.plan = data["机床计划"]
        self.p = self.plan["cases"]["V"]["demo"]
        self.rows = data["核对"]
        for k, content in (("台架", self.p["nc"]["program"]), ("记录", "fixture")):
            path = self.stage/(k+".txt")
            path.write_bytes(content.encode())
            self.rows[k].update(文件=str(path), 摘要=hashlib.sha256(path.read_bytes()).hexdigest(),
                                位置="样本", 证据="合成测试", 状态="通过")

    def test_ok(self):
        out = machine_tool.verify(self.plan, self.rows)
        self.assertEqual(out["V.demo.minimum"], 3)
        self.assertAlmostEqual(out["V.demo.hours"], 50852.93, places=2)
        self.assertAlmostEqual(out["V.demo.torque_G1"], 120.96667, places=4)

    def test_faults(self):
        for field, value in [
            ("selected","T"), ("drive","固定比"), ("motor.1",1800),
            ("overlap",1), ("motor.0",301), ("gears.G2.teeth.0.0",33),
            ("gears.G3.plot.1",905), ("layout.centers.B.0",-40),
            ("shift.states.N",["G1"]), ("shaft.beam.4",.0001),
            ("bearing.rating.1",60000), ("brake.3",5), ("interfaces.轴颈.1",59),
            ("stock.外圆.2.0.0",1.6), ("nc.card.2",650), ("simulation.alarms",[1]),
            ("report.en",[]), ("versions.记录","B"), ("simulation.digest","0"),
            ("gears.G2.eta",.5), ("motor.0",True), ("bearing.loads.G1.0",.6),
            ("gears.G3.limit",1799), ("reverse.required",130), ("brake.5",1),
            ("nc.safe",61), ("simulation.programDigest","0"), ("report.pages",{}),
            ("omit",{"V15":"跳过"}), ("nc.program","G71"), ("gears.G1.ratio",.32)]:
            with self.subTest(field=field):
                plan = deepcopy(self.plan)
                target = plan["cases"]["V"]["demo"]
                keys = field.split(".")
                for k in keys[:-1]:
                    target = target[int(k) if isinstance(target,list) else k]
                target[int(keys[-1]) if isinstance(target,list) else keys[-1]] = value
                with self.assertRaises(ValueError):
                    machine_tool.verify(plan,self.rows)

    def test_dxf(self):
        path = self.root/"plot.dxf"
        drive_plot.draw(self.p, path)
        doc = drive_plot.ezdxf.readfile(path)
        doc.modelspace().query("LWPOLYLINE")[1].translate(0,1,0)
        doc.saveas(path)
        with self.assertRaises(ValueError):
            drive_plot.verify(self.p, path)

    def test_direct(self):
        from variable_drive import reach
        self.p.update(drive="单级直驱", spindle=[300,900,1800], gears={
            "D":dict(eta=1, fixed=1, teeth=[], ratio=1, plot=[300,900,1800], limit=1800)})
        self.assertEqual(reach(self.p)["minimum"],1)

    def test_limits(self):
        self.p["order"] = ["G1", "G2", "G3"]
        self.p["gears"] = dict(reversed(list(self.p["gears"].items())))
        machine_tool.verify(self.plan, self.rows)
        self.p["simulation"]["required"] = "整机碰撞"
        with self.assertRaisesRegex(ValueError, "仿真深度"):
            machine_tool.verify(self.plan, self.rows)
        self.p["simulation"]["type"] = "整机碰撞"
        Path(self.rows["台架"]["文件"]).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "实际程序"):
            machine_tool.verify(self.plan, self.rows)

    def test_scope(self):
        self.p["omit"] = {"V17":"仅机械与工艺"}
        del self.p["report"]
        del self.rows["台架"]["机床复核"]["逐项"]["demo"]["V17"]
        with self.assertRaisesRegex(ValueError, "必核项"):
            machine_tool.verify(self.plan, self.rows)
        self.p["mandatory"].remove("V17")
        machine_tool.verify(self.plan, self.rows)

    def test_release(self):
        req = dict(编号="X", 来源="合成", 要求="无级变速主传动", 对象=list(self.rows))
        def run(*args):
            return subprocess.run([sys.executable,"-B","-X","utf8",*args],
                                  capture_output=True,encoding="utf8",timeout=60)
        def release():
            data = dict(来源=["合成"],新增=[req],变更={})
            (self.root/"R0001.json").write_text(json.dumps(data),encoding="utf8")
            r = run(ROOT/"scripts/ledger.py",self.root,"plan")
            self.assertIn("V01",r.stderr)
            rev = dict(用途="final",版本=json.loads(r.stdout)["版本"],核对={"X":self.rows})
            (self.root/"R0001.复核.json").write_text(json.dumps(rev),encoding="utf8")
            return run(ROOT/"scripts/release.py","final",self.root,self.stage)
        self.assertIn("缺无级主传动工况",release().stderr)
        req["机床计划"] = self.plan
        good = release()
        self.assertEqual(good.returncode,0,good.stderr)
        del self.rows["台架"]["机床复核"]["逐项"]["demo"]["V16"]
        self.assertIn("范围不完整",release().stderr)


if __name__ == "__main__":
    unittest.main()
