import unittest
from motor_drive import FIELDS, check, match

class TestDrive(unittest.TestCase):
    def setUp(self):
        self.data = {"expected": {}, "actual": {}}
        for k, fields in FIELDS.items():
            row = dict.fromkeys(fields.split(), 2)
            if k == "底座孔":
                row["连通油腔"] = False
            self.data["expected"][k] = {"甲":dict(row,来源="样图1")}
            self.data["actual"][k] = {"甲":dict(row,证据="剖面1")}

    def test_fields(self):
        self.assertEqual(check(self.data), [])
        for k, fields in FIELDS.items():
            for f in fields.split():
                row = self.data["actual"][k]["甲"]
                old = row.pop(f)
                self.assertIn(k+"/甲 "+f,check(self.data))
                row[f] = old

    def test_leak(self):
        for s in self.data.values():
            s["底座孔"]["甲"].update(剩余壁厚=0,连通油腔=True)
        self.assertTrue(check(self.data))

    def test_limit(self):
        self.assertTrue(match([1,3],2))
        self.assertFalse(match(3,2))
        self.assertFalse(match(0,False))
        self.assertFalse(match([1,3],float("nan")))

    def test_instances(self):
        self.data["actual"]["挡油环"]["乙"] = {}
        del self.data["actual"]["轴端"]["甲"]
        self.data["actual"]["电机"]["甲"].pop("证据")
        self.assertEqual(len(check(self.data)),3)

if __name__ == "__main__":
    unittest.main()
