"""Integration test using an isolated synthetic package."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AutomationRelease(unittest.TestCase):
    def test_release(self):
        data = json.loads((ROOT / "examples/mechatronics.json").read_text(encoding="utf-8-sig"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = folder / "stage"
            stage.mkdir()
            file = stage / "example.txt"
            file.write_bytes(b"synthetic test only")
            from mechatronics import calculate
            data["联查"]={"模拟卡":list(calculate(data))}
            req=dict(编号="P",来源="模拟",要求="联查",对象=["模拟卡"],专项="机电",机电计划=data)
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
                return subprocess.run(cmd + [str(ROOT / "scripts/release.py"), result["用途"],
                                             str(folder), str(stage)], capture_output=True,
                                      encoding="utf8", timeout=60)

            self.assertNotEqual(release().returncode, 0)
            row["机电复核"]={k:[v,"实测"] for k,v in calculate(data).items()}
            good = release()
            self.assertEqual(good.returncode, 0, good.stderr)
            row["机电复核"]["步进梁/步距"][0] += 5
            self.assertIn("回读不符", release().stderr)
            import pymupdf
            src = file.rename(folder/"source.txt")
            file = stage/"模拟预览.pdf"
            with pymupdf.open() as doc:
                doc.new_page().insert_text((25,50),"SYNTHETIC")
                doc.save(file)
            result.update(用途="preview",逐页={file.name:[dict(页=1,图面="通过",水印="通过",证据="模拟记录")]},
                          源图核查=[dict(源图=str(src),摘要=row["摘要"],状态="通过",证据="模拟")])
            row.update(文件=str(file),摘要=hashlib.sha256(file.read_bytes()).hexdigest())
            self.assertIn("回读不符", release().stderr)
            row["机电复核"]["步进梁/步距"][0] -= 5
            good = release()
            self.assertEqual(good.returncode, 0, good.stderr)



if __name__ == "__main__":
    unittest.main()
