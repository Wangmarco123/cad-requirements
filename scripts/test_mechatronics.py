import json
import unittest
from pathlib import Path

from mechatronics import calculate, continuous, power, verify


class Checks(unittest.TestCase):
    def setUp(self):
        self.raw = (Path(__file__).resolve().parents[1]/"examples/mechatronics.json").read_text(encoding="utf8")
        self.plan = json.loads(self.raw)

    def test_geometry(self):
        out = calculate(self.plan)
        self.assertEqual(out["步进梁/步距"], 48)
        self.assertEqual(out["输送/每分件数"], 10)
        self.assertEqual(out["同步带/带长"], 500)

    def test_reject(self):
        for path, value in [
            ("步进梁 相位差", 180), ("步进梁 交接高", -25), ("步进梁 从半径", 26),
            ("步进梁 抬升需求", 18), ("步进梁 工位距", 50), ("步进梁 轴距", 205),
            ("同步带 带齿", 99), ("同步带 输入转速", 9), ("同步带 节距", float("nan")),
            ("电控 分配 原位","Q0.0"), ("电控 程序 运行","Q0.1"), ("电控 容量 Q",1),
            ("电控 普通线圈",["运行","运行"]), ("网络 实接网络 L2",["X2.2","X2.3"]),
            ("输送 空程",1), ("输送 动作秒",6), ("循环 采样 0 2",True),
            ("循环 采样 3 2",True), ("循环 采样 1 3",["运行","反向"]),
            ("循环 采样 3 3",["运行"]), ("循环 采样 2 3",["不存在"])]:
            with self.subTest(path=path):
                plan = json.loads(self.raw)
                node = plan["模块"]
                *parts, key = [int(x) if x.isdigit() else x for x in path.split()]
                for part in parts:
                    node = node[part]
                node[key] = value
                with self.assertRaises(ValueError):
                    calculate(plan)

    def test_partial_scope(self):
        d = self.plan["模块"]["输送"]
        d.update(行程=53,空程=5)
        plan = {"模块":{"输送":d}}
        out = calculate(plan)
        plan["联查"] = {"A":list(out)[:1],"B":list(out)[1:]}
        rows = {k:{"机电复核":{x:[out[x], "位置1"] for x in keys}}
                for k,keys in plan["联查"].items()}
        verify(plan,rows)
        rows["A"]["机电复核"]["输送/有效移距"][1] = " "
        with self.assertRaises(ValueError):
            verify(plan,rows)

    def test_capacity(self):
        d = dict(速度米每秒=1,效率=0.8,阻力牛=80,工况系数=1,额定瓦=100,可用启动扭矩=8,需求启动扭矩=7)
        self.assertEqual(power(d)["所需瓦"],100)
        with self.assertRaises(ValueError):
            power(dict(d,额定瓦=99))
        self.assertAlmostEqual(continuous(dict(直径=100,转速=60,滑差=0,中心距=100,件长=80))["线速"],314.159,3)

    def test_sections(self):
        d = self.plan["模块"]["步进梁"]
        d["断面"] = [[15,12,26]]
        calculate(self.plan)
        d["断面"] = [[15,13,26]]
        with self.assertRaises(ValueError):
            calculate(self.plan)
        self.assertEqual(continuous(dict(链节距=10,齿数=25,转速=60,滑差=0,中心距=125,件长=80))["每分件数"],120)

    def test_reverse_order(self):
        self.plan["模块"]["网络"]["实接网络"]["L2"].reverse()
        self.plan["模块"]["步进梁"]["相位差"] = 360
        calculate(self.plan)


if __name__ == "__main__":
    unittest.main()
