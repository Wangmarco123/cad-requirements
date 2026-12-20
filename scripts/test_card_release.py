"""Integration test using an isolated synthetic package."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CardRelease(unittest.TestCase):
    def test_release(self):
        data = json.loads((ROOT / "examples/process_card.json").read_text(encoding="utf-8-sig"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = folder / "stage"
            stage.mkdir()
            file = stage / "example.txt"
            file.write_bytes(b"synthetic test only")
            req = dict(编号="P", 来源="模拟", 要求="分序核对", 对象=["模拟卡"],
                       工序计划=data["工序计划"])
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

            self.assertIn("工序回读", release().stderr)
            result["工序回读"] = {"P": data["工序回读"]}
            normal = release()
            self.assertEqual(normal.returncode, 0, normal.stderr)
            data["工序回读"]["A20"]["朝向"] = "相反"
            wrong = release()
            self.assertNotEqual(wrong.returncode, 0)
            self.assertIn("朝向", wrong.stderr)


if __name__ == "__main__":
    unittest.main()
