"""Mechanical projects: scoped coverage, independent readback and evidence."""
import json
import math
import re
import sys
from pathlib import Path
from material_handling import calculate
from production_capacity import label, check, number

G = dict(zip((f"G{i:02}" for i in range(1, 17)),
             "任务书 教师意见 场景 方案比较 参数来源 机构完整 传动 产能 三维 图纸 仿真 公式 真实性 文献约束 成果一致 答辩".split()))
T = dict(zip((f"T{i:02}" for i in range(9, 25)),
             "规格 储料 分离 产能 纠偏 定位 接触 调节 升降 承托 堆叠 移载 异常 防护 仿真 成果".split()))
AUTO = {"T09": "规格", "T10": "储料", "T11": "分离", "T12": "产能", "T13": "纠偏",
        "T17": "升降", "T19": "堆叠", "T20": "移载", "G11": "静力", "T23": "静力", "G08": "产能", "G14": "文献"}


def routes(a):
    text = re.sub(r"\s+", "", a.get("要求", ""))
    scopes = set()
    if a.get("专项") == "局部复绘" and a.get("范围依据", "").strip():
        return scopes
    if a.get("专项") == "机械毕设" or (
        "综合设计" in text and re.search("机械臂|机械手|dobot", text, re.I)
    ) or (
        re.search("毕业设计|毕业论文|毕设|课程设计|机械类论文", text) and
        (a.get("专业") == "01" or re.search("机械|机电|机构|减速器|机床|输送|装置|传动|机械臂|自动化设备", text))
    ):
        scopes.add("G")
    if a.get("专项") == "物料整理" or re.search(
        "自动拍齐|拍齐与归正|拍齐归正|混合规格供料|混合规格物料整理|自动分离供料|差速纠偏|柔性归正|自动堆叠|自动码垛|自动分本|混合物料整理|连续物料整理|自动理料|书本归正", text
    ):
        scopes.add("T")
    return scopes


def plan(a):
    d = a["机械专项计划"]
    scopes = set(d["范围"])
    check(scopes and routes(a) <= scopes <= {"G", "T"}, "专项范围不匹配")
    expected = set().union(*(G if x == "G" else T for x in scopes))
    skip = d.get("不适用", {})
    active = expected-set(skip)
    check(set(skip) <= expected and all(any(k.startswith(x) for k in active) for x in scopes),
          "缺适用项或编号越界")
    if "G" in scopes:
        check({"G01", "G05", "G15"} <= active, "缺任务、参数或同版核查")
    if "T" in scopes:
        check({"T09", "T24"} <= active, "缺规格或成果核查")
    for reason in skip.values():
        label(reason)
    links = d["联查"]
    check(set(links) == set(a["对象"]), "专项对象不全")
    covered, cases = set(), set()
    for obj, link in links.items():
        codes = set(link["项目"])
        check(codes and codes <= active, "对象适用项异常 "+obj)
        covered.update(codes)
        cases.update(link["工况"])
    check(covered == active, "适用项未覆盖 "+str(sorted(active-covered)))
    data = d.get("工况", {})
    check(cases == set(data), "工况未关联或不存在")
    results = calculate(data)
    manual = d.get("另法", {})
    check(set(manual) <= active, "另法编号不匹配")
    for reason in manual.values():
        label(reason)
    for obj, link in links.items():
        methods = {data[x]["类型"] for x in link["工况"]}
        for code in link["项目"]:
            if code in AUTO and code not in manual:
                check(AUTO[code] in methods, obj+" 缺复算或另法依据 "+code)
    for name, v in d.get("同版量", {}).items():
        label(name)
        label(v["单位"])
        label(v["来源"])
        number(v["值"], signed=True)
        number(v["允差"], True)
        check(len(set(v["对象"])) >= 2 and set(v["对象"]) <= set(links), "同版量关联不足")
    return results


def compare(want, got, field):
    if isinstance(want, dict):
        check(isinstance(got, dict) and set(want) == set(got), field+" 回读字段不符")
        for k in want:
            compare(want[k], got[k], field+"/"+k)
    elif type(want) in (int, float):
        check(math.isclose(want, number(got, signed=True), rel_tol=1e-8, abs_tol=1e-9),
              field+" 回读不符")
    else:
        check(want == got, field+" 回读不符")


def verify(a, rows):
    check("机械专项计划" in a, "缺机械专项计划")
    results = plan(a)
    d = a["机械专项计划"]
    for obj, link in d["联查"].items():
        row = rows[obj]
        proof = row.get("机械专项复核", {})
        check(proof.get("摘要") == row["摘要"], obj+" 专项证据版本不符")
        check(set(proof["逐项"]) == set(link["项目"]), obj+" 专项证据缺项")
        for code, evidence in proof["逐项"].items():
            for key in ("位置", "依据", "实查"):
                label(evidence[key])
            check(evidence["结论"] == "通过", code+" 尚未核实")
            if code in ("G11", "T23"):
                for key in ("模型版", "原生工程", "求解记录", "边界复核", "网格复核", "结果对照"):
                    label(evidence[key])
                for case in link["工况"]:
                    item = d["工况"][case]
                    if item["类型"] == "静力":
                        check(item["模型版"] == evidence["模型版"] and
                              item["求解记录"] == evidence["求解记录"], "求解证据不一致")
        compare({k: results[k] for k in link["工况"]}, proof["回读"], obj)
        for name, v in d.get("同版量", {}).items():
            if obj in v["对象"]:
                r = proof["同版量"][name]
                label(r["位置"])
                check(r["单位"] == v["单位"] and math.isclose(number(r["值"], signed=True),
                      v["值"], rel_tol=0, abs_tol=v["允差"]), obj+" 同版量不符 "+name)


if __name__ == "__main__":
    print(json.dumps(plan(json.loads(Path(sys.argv[1]).read_text("utf-8-sig"))), ensure_ascii=False))
