import json
import unittest
from pathlib import Path
from mineral_layout import audit


class Layout(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1]/"examples"/"mineral_layout.json"
        self.data = json.loads(path.read_text(encoding="utf-8-sig"))

    def test_ok(self):
        self.assertEqual(audit(self.data), [])

    def test_faults(self):
        for field, value, issue in [
            ("横.定位", 100, "定位"), ("纵.楼面", 3100, "楼面"),
            ("横.标高", 3100, "标高"), ("纵.支承", {}, "缺支承"),
            ("横.支承.左", [3210,3310,3310,100], "落地"),
            ("横.支承.左", [3200,3300,3400,100], "支脚"),
            ("纵.支承.左", [3200,3320,3320,120], "跨图垫高"),
            ("纵.支承.左", [3200,3320,3320,100], "垫高"),
            ("窗口", [10,0,300,200], "裁框"), ("主体", [40,55,270,175], "偏心"),
            ("标题栏", [220,5,295,60], "压标题栏"),
            ("标题栏", [220,5,299,35], "越界")]:
            with self.subTest(field=field, issue=issue):
                data = json.loads(json.dumps(self.data))
                obj = data["设备"]["A"] if "." in field else data["图幅"]["甲图"]
                *keys, k = field.split(".")
                for part in keys:
                    obj = obj[part]
                obj[k] = value
                self.assertIn(issue, str(audit(data)))

    def test_missing(self):
        self.data["清单"].append("B")
        self.assertIn("B", str(audit(self.data)))
        self.data["误差"] = float("nan")
        with self.assertRaises(ValueError):
            audit(self.data)
