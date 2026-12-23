import json
import unittest
from pathlib import Path
from bevel import check


class TestBevel(unittest.TestCase):
    def test_cases(self):
        src = (Path(__file__).resolve().parents[1]/"examples/bevel.json").read_text("utf-8-sig")
        self.assertEqual(check(json.loads(src)), [])
        for path, value in [
                ("gears.0.angle", 40), ("gears.0.apex", [0,1,0]), ("gears.1.m", 3),
                ("gears.0.axis", [0,1,0]), ("gears.0.back", [-24,0,0]),
                ("gears.0.tip", 36), ("gears.1.width", 30), ("bearings.0.shaft", 31),
                ("bearings.0.seat", 63), ("bearings.0.direction", -1), ("holes.0.lid", [13,55]),
                ("fits.0.part", 61), ("fits.1.part", 12), ("chains.0.total", 55),
                ("sheets", []), ("parts.0.count", 2), ("measures.0.verified", False)]:
            with self.subTest(path=path):
                data = obj = json.loads(src)
                *keys, last = path.split(".")
                for k in keys:
                    obj = obj[int(k) if k.isdigit() else k]
                obj[last] = value
                self.assertTrue(check(data))


if __name__ == "__main__":
    unittest.main()
