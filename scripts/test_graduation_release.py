"""Integration test using an isolated synthetic package."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GraduationRelease(unittest.TestCase):
    def test_release(self):
        data = json.loads((ROOT / "examples/synthetic.mechanical.json").read_text(encoding="utf-8-sig"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = folder / "stage"
            stage.mkdir()
            file = stage / "example.txt"
            file.write_bytes(b"synthetic test only")
            from graduation_design import plan as calculate
            req = data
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
            items = data["机械专项计划"]["联查"]["模拟卡"]["项目"]
            evidence = dict(位置="模拟页",依据="模拟输入",实查="模拟核对",结论="通过",模型版="V1",
                            原生工程="测试工程",求解记录="算例A",边界复核="工况表",网格复核="复算表",结果对照="试验表")
            proof = dict(摘要=row["摘要"],逐项={k:evidence.copy() for k in items},回读=calculate(data))
            row["机械专项复核"] = proof
            good = release()
            self.assertEqual(good.returncode, 0, good.stderr)
            proof["逐项"]["G11"]["求解记录"] = "旧版"
            self.assertIn("求解证据不一致", release().stderr)
            proof["逐项"]["G11"]["求解记录"] = "算例A"
            proof["回读"]["节拍"]["折算件时"] += 5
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
            self.assertIn("专项证据版本不符", release().stderr)
            proof["摘要"] = row["摘要"]
            self.assertIn("回读不符", release().stderr)
            proof["回读"]["节拍"]["折算件时"] -= 5
            good = release()
            self.assertEqual(good.returncode, 0, good.stderr)



if __name__ == "__main__":
    unittest.main()
