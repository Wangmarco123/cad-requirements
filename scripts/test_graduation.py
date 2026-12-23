import copy
import json
import unittest
from pathlib import Path
from graduation_design import routes, plan, verify
from dispatch import run

FILE = Path(__file__).resolve().parents[1]/"examples/synthetic.mechanical.json"


class General(unittest.TestCase):
    def setUp(self):
        self.a = json.loads(FILE.read_text(encoding="utf8"))
        self.d = self.a["机械专项计划"]
        self.c = self.d["工况"]

    def test_routes(self):
        for x in ("机电毕业设计", "机械类毕业论文", "减速器课程设计", "机械毕设"):
            self.assertEqual(routes(dict(要求=x)), {"G"})
        self.assertEqual(routes(dict(要求="毕业设计", 专业="01")), {"G"})
        self.assertEqual(routes(dict(要求="自动拍齐与归正装置的毕业设计")), {"G", "T"})
        for x in ("公寓毕业设计", "轴承座局部复绘", "普通输送", "论文排版"):
            self.assertFalse(routes(dict(要求=x)))
        self.assertFalse(routes(dict(要求="自动拍齐", 专项="局部复绘", 范围依据="仅复制图框")))

    def test_answers(self):
        res = plan(self.a)
        self.assertEqual(run(FILE, "")["cad-requirements"]["初筛"], res)
        self.assertEqual(res["节拍"]["折算件时"], 779)
        self.assertEqual(res["节拍"]["理论件时"], 900)
        self.assertEqual(res["缓冲"]["容量"], 20)
        self.assertAlmostEqual(res["托架"]["转矩Nm"], 0.2652582385)
        self.assertAlmostEqual(res["支承"]["最小余边"], 24.490316)
        self.assertEqual(res["引用"]["起年"], 2028)
        self.c["缓冲"].update(限重=0.3, 单重=0.1)
        self.assertEqual(plan(self.a)["缓冲"]["容量"], 3)

    def test_bad_inputs(self):
        for k, field, bad in [
            ("缓冲","限重",0.4), ("包络","规格",{"长":[10,12,15,11,16]}),
            ("摩擦","面积",10), ("摩擦","压紧力",6), ("摩擦","阻滞力",2),
            ("节拍","目标件时",780), ("节拍","目标件时",761), ("节拍","合格率",True),
            ("节拍","缓存事件",[3]), ("节拍","缓存事件",[-2]), ("节拍","实测合格件",900),
            ("节拍","统计秒",50), ("节拍","合格率",float("nan")),
            ("归正","左速",80), ("归正","可用长度",54), ("归正","纵偏差",-2),
            ("托架","效率",1.1), ("托架","许用转速",239), ("托架","许用轴力",299),
            ("托架","丝杠端可用转矩",0.265), ("支承","限高",24), ("支承","限重",2),
            ("支承","加速度",2), ("输出","有效行程",179), ("输出","可用推力",8),
            ("支架","求解版","old"), ("支架","施加载荷N",100), ("支架","位移限mm",0.19),
            ("支架","许用MPa",19), ("支架","手算MPa",15), ("支架","收敛限",0.02),
            ("支架","网格",[[10,20,0.1]]), ("引用","年数",2), ("引用","英文条数",2),
            ("引用","必含",["P"]), ("引用","正文编号",["1"]), ("引用","总条数",4),
            ("引用","语种范围",["中文"]), ("引用","截止年",2029)]:
            with self.subTest(k=k, field=field, bad=bad):
                a = copy.deepcopy(self.a)
                a["机械专项计划"]["工况"][k][field] = bad
                with self.assertRaises(ValueError):
                    plan(a)

    def test_interfaces(self):
        self.c["支承"]["自顶向下"][0]["中心"] = 35
        with self.assertRaisesRegex(ValueError, "倾覆"):
            plan(self.a)

    def test_duplicates(self):
        r, s, _ = self.c["引用"]["条目"]
        r["DOI"] = "10.1234/test"
        s["DOI"] = "https://doi.org/10.1234/TEST"
        with self.assertRaisesRegex(ValueError, "DOI"):
            plan(self.a)
        del s["DOI"]
        s["题名"] = r["题名"].lower()
        with self.assertRaisesRegex(ValueError, "题名"):
            plan(self.a)

    def test_scope(self):
        self.d["联查"]["模拟卡"]["项目"].remove("T15")
        with self.assertRaisesRegex(ValueError, "未覆盖"):
            plan(self.a)
        self.d["不适用"] = {"T15":"无接触工况的独立合成测试"}
        plan(self.a)
        self.d["范围"] = ["T"]
        with self.assertRaisesRegex(ValueError, "范围"):
            plan(self.a)

    def test_cross_object(self):
        self.a.update(要求="机械毕业设计", 对象=["图", "书"])
        self.d.update(范围=["G"], 工况={}, 联查={k:dict(项目=["G01","G05","G15"],工况=[])
                      for k in self.a["对象"]}, 不适用={f"G{i:02}":"仅测同版量" for i in range(1,17)
                      if i not in (1,5,15)}, 同版量={"长度":dict(单位="mm", 值=10, 允差=0, 来源="测试", 对象=["图","书"])})
        item = dict(位置="页码1",依据="输入记录",实查="核对总长",结论="通过")
        rows = {x:dict(摘要=x,机械专项复核=dict(摘要=x,逐项={k:item for k in ("G01","G05","G15")},
                回读={},同版量={"长度":dict(值=10,单位="mm",位置="标注")}))
                for x in self.a["对象"]}
        verify(self.a, rows)
        rows["书"]["机械专项复核"]["同版量"]["长度"]["值"] = 9
        with self.assertRaisesRegex(ValueError, "同版量"):
            verify(self.a, rows)


if __name__ == "__main__":
    unittest.main()
