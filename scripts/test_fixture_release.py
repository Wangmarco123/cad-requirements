"""Integration test using an isolated synthetic package."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FixtureRelease(unittest.TestCase):
    def test_release(self):
        data = json.loads((ROOT / "examples/fixture.json").read_text(encoding="utf-8-sig"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = folder / "stage"
            stage.mkdir()
            file = stage / "example.txt"
            file.write_bytes(b"synthetic test only")
            from fixture import calculate
            data["联查"]={"模拟卡":list(calculate(data))}
            req=dict(编号="P",来源="模拟",要求="专用夹具",对象=["模拟卡"],专项="夹具",夹具计划=data)
            ledger = folder / "R0001.json"
            ledger.write_text(json.dumps(dict(来源=["模拟"], 新增=[req], 变更={})), encoding="utf8")
            cmd = [sys.executable, "-B", "-X", "utf8"]
            plan = json.loads(subprocess.check_output(cmd + [str(ROOT / "scripts/ledger.py"),
                                                            str(folder), "plan"]))
            row = dict(文件=str(file), 摘要=hashlib.sha256(file.read_bytes()).hexdigest(),
                       状态="通过", 位置="模拟卡", 证据="测试")
            result = dict(用途="final", 版本=plan["版本"], 核对={"P": {"模拟卡": row}})

            def release():
                review = folder / "R0001.复核.json"
                review.write_text(json.dumps(result), encoding="utf8")
                return subprocess.run(cmd + [str(ROOT / "scripts/release.py"), "final",
                                             str(folder), str(stage)], capture_output=True,
                                      encoding="utf8", timeout=60)

            self.assertNotEqual(release().returncode, 0)
            row["夹具复核"]={k:[v,"实测"] for k,v in calculate(data).items()}
            good = release()
            self.assertEqual(good.returncode, 0, good.stderr)
            row["夹具复核"]["切向力"][0] += 5
            self.assertIn("回读不符", release().stderr)


if __name__ == "__main__":
    unittest.main()
