import json
import unittest
from pathlib import Path
from process_cards import check, cutting


class Cards(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/process_card.json"
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        self.plan, self.obs = data["工序计划"], data["工序回读"]

    def test_normal(self):
        check(self.plan, self.obs)

    def test_observations(self):
        for key, value in [("图示", ["底座", "导孔", "侧孔"]), ("图示", ["导孔"]),
                           ("加粗", ["底座"]), ("朝向", "反向"), ("定位", ""),
                           ("夹紧", "错面"), ("进给", "向右"), ("视图", []), ("切削", [])]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                check(self.plan, dict(self.obs, A10=dict(self.obs["A10"], **{key: value})))

    def test_chain(self):
        row = self.obs["A10"]["切削"][0]
        for key, val in [("次数", True), ("切深", 2), ("切前", 21), ("目标", 17),
                         ("单边留量", 1), ("直径留量", .5), ("转速", 0),
                         ("线速度", 28.4), ("每转进给", float("nan"))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                cutting(dict(row, **{key: val}), {})
        with self.assertRaises(ValueError):
            cutting(row, {"导孔": 15})
        with self.assertRaises(ValueError):
            cutting(dict(row, 验收区间=[19, 20]), {})
        cutting(dict(row, 类型="外径", 切前=22, 目标=17), {})
        cutting(dict(类型="平面", 切前=16, 切后=18, 目标=18.5, 单边留量=.5,
                     齿数=4, 每齿进给=.05, 次数=2, 切深=1, 计算直径=18,
                     转速=500, 线速度=28.3, 每转进给=.2, 尺寸链="高度"), {})

    def test_tap_and_milling(self):
        row = dict(self.obs["A20"]["切削"][1], 类型="攻丝", 导程=1.5, 每转进给=1.5)
        cutting(row, {})
        for r in [dict(row, 每转进给=.75), dict(row, 类型="平面", 齿数=4, 每齿进给=.1)]:
            with self.assertRaises(ValueError):
                cutting(r, {})

    def test_route(self):
        with self.assertRaises(ValueError):
            check(dict(self.plan, 末态=["底座"]), self.obs)
        with self.assertRaises(ValueError):
            check(dict(self.plan, 路线=self.plan["路线"] * 2), self.obs)
        self.plan["初始"].append("铸芯孔")
        self.plan["路线"][0]["移除"] = ["铸芯孔"]
        check(self.plan, self.obs)


if __name__ == "__main__":
    unittest.main()
