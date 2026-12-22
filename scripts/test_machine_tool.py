import json
import unittest
from pathlib import Path
from machine_tool import verify, calculate
from machine_transmission import pairs, structures, group_candidates


class Machine(unittest.TestCase):
    def setUp(self):
        data = json.loads((Path(__file__).resolve().parents[1]/"examples/machine_tool.json").read_text(encoding="utf8"))
        self.plan, self.rows = data["机床计划"], data["核对"]
        self.c = self.plan["cases"]

    def test_ok(self):
        r = verify(self.plan, self.rows)
        self.assertEqual(r["M02.B.reverse2"], 800)
        self.assertEqual(r["M04.D.usable"], 160)
        self.assertIn((2, 3, 2), list(structures(12)))
        self.assertEqual(pairs(.5, 90, 20, 0), [(30, 60)])

    def test_negative(self):
        for tag, key, value in [
            ("M01","groups",[[2,1,3],[2,1,3]]), ("M01","groups",[[2,1,3],[2,2,3]]),
            ("M04","d",31), ("M04","D",29), ("M04","allow",.01),
            ("M04","bearing",[20,100,3,500,2000]), ("M04","beam",[250,60,800,210000,.00001,.001]),
            ("M05","force",1), ("M05","heat",[500,60,40]), ("M06","stroke",10),
            ("M06","states",{"N":["a","b"]}), ("M07","A",["OD",[[73,74],[72,73]],[[1,2]]]),
            ("M08","steps",[["1",["blank"],["blank"],[]],["2",["blank"],[],["bore"]]]),
            ("M09","B",["ID",[[30,31],[28,29]],[[1,2]]]), ("M10","P",[40,60,400,.2,1,120,2,1,[500]]),
            ("M11","L",[25,20,40,1]), ("M03","mesh",[0,22,4,24,20]),
            ("M02","rpm",float("nan")), ("M02","tol",True)]:
            with self.subTest(tag=tag, key=key):
                case = next(iter(self.c[tag].values()))
                with self.assertRaises(ValueError):
                    calculate({**self.c, tag: {"X":dict(case, **{key:value})}})

    def test_link(self):
        self.rows["合成书"]["机床复核"]["values"]["转速"][0] = 101
        with self.assertRaisesRegex(ValueError, "图书数据"):
            verify(self.plan, self.rows)

    def test_gear(self):
        g = self.c["M02"]["B"]["forward"]["groups"][0]
        g[1][0][1] += 1
        with self.assertRaisesRegex(ValueError, "中心距"):
            calculate(self.c)
        g[1] = g[0]
        with self.assertRaisesRegex(ValueError, "重复挡"):
            calculate(self.c)

    def test_reverse(self):
        self.c["M02"]["B"]["reverse"]["groups"][0][0] = [["I>II",45,45,2,.98]]
        with self.assertRaisesRegex(ValueError, "旋向"):
            calculate(self.c)

    def test_missing_reverse(self):
        self.c["M02"]["B"].pop("reverse")
        with self.assertRaisesRegex(ValueError, "反转支路"):
            calculate(self.c)

    def test_text(self):
        self.rows["合成书"]["机床复核"]["values"]["材料"][0] = "示例材料乙"
        with self.assertRaisesRegex(ValueError, "文字不符"):
            verify(self.plan, self.rows)

    def test_search(self):
        self.assertEqual(list(group_candidates([.5, 1], [89, 90], 20, 0)),
                         [(90, ((30, 60), (45, 45)))])

    def test_disconnect(self):
        self.c["M02"]["B"]["reverse"]["groups"][0][0].pop()
        with self.assertRaisesRegex(ValueError, "路径"):
            calculate(self.c)

    def test_mismatch(self):
        self.c["M02"]["B"]["forward"]["targets"][1] += 1
        with self.assertRaisesRegex(ValueError, "结构网"):
            calculate(self.c)

    def test_boundary(self):
        s = self.c["M04"]["D"]
        s["taper"][2] = 160
        calculate(self.c)
        s["taper"][2] += .01
        with self.assertRaises(ValueError):
            calculate(self.c)


if __name__ == "__main__":
    unittest.main()
