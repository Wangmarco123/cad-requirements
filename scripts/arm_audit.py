"""轴线相交的回转双臂定位机构，角度为度，长度为毫米。"""
import math
import re
from production_capacity import check, number, label


def applies(a):
    text = a["要求"]
    return "机械臂计划" in a or a.get("专项") == "机械臂" or bool(
        re.search("机械臂|机械手|dobot", text, re.I)
        and re.search("综合设计|课程设计|毕业设计|运动规划|运动学仿真", text)
        and not (a.get("专项") == "局部复绘" and a.get("范围依据", "").strip()))


def quota(d, objects):
    seen, total = set(), 0
    for sheet in d["图纸"]:
        key = label(sheet["图号"]).casefold()
        check(key not in seen and sheet["对象"] in objects, "图号重复或对象缺失")
        seen.add(key)
        check(sheet["类别"] in ("装配", "零件"), "仅计机械图")
        check(sheet["图幅"] in ("A0", "A1", "A2", "A3", "A4"), "图幅异常")
        total += 2 ** -int(sheet["图幅"][1])
    check(total >= number(d["最低A0"]), "图量不足")
    return total


def trace(d, lengths):
    l1, l2, height = lengths
    tol = number(d["位置允差"])
    limits = d["限位"]
    check(len(limits) == 3 and len(d["采样"]) >= 2, "缺限位或轨迹")
    prev, worst = None, 0
    for row in d["采样"]:
        t = number(row["秒"], True)
        q = [number(v, signed=True) for v in row["角度"]]
        check(len(q) == 3, "定位轴数异常")
        for v, (lo, hi, speed) in zip(q, limits):
            number(speed)
            check(number(lo, signed=True) <= v <= number(hi, signed=True), "关节越限")
        if prev:
            dt = t - prev[0]
            check(dt > 0, "时间不递增")
            for v, old, limit in zip(q, prev[1], limits):
                check(abs(v-old) <= number(limit[2])*dt+1e-9, "超速或逆解跳变")
        prev = t, q
        yaw, arm, elbow = map(math.radians, q)
        r, z = l1*math.cos(arm), height+l1*math.sin(arm)
        for key in ("肘点", "腕点", "逆解目标"):
            if key == "腕点":
                r += l2*math.cos(arm+elbow)
                z += l2*math.sin(arm+elbow)
            xyz = (r*math.cos(yaw), r*math.sin(yaw), z)
            delta = math.dist(xyz, [number(x, signed=True) for x in row[key]])
            check(delta <= tol, key+"偏差超限")
            worst = max(worst, delta)
    return worst


def plan(a):
    d = a["机械臂计划"]
    label(d["来源位置"])
    key = label(d["选行"])
    values = [number(x) for x in d["参数表"][key]]
    l1, l2, span, height, mass = values
    check([number(x) for x in d["设计值"]] == values, "设计值与选行不符")
    if not math.isclose(span, l1+l2, rel_tol=0, abs_tol=1e-8):
        label(d.get("臂展差异依据"))
    result = {"参数": values}
    if "图量" in d:
        result["折合A0"] = quota(d["图量"], a["对象"])
    if "轨迹" in d:
        result["最大误差"] = trace(d["轨迹"], (l1, l2, height))
    if "载荷" in d:
        case = d["载荷"]
        torque = mass*9.81*number(case["水平力臂"])/1000
        check(number(case["肩轴可用力矩"]) >=
              (torque + number(case["附加同向力矩"], True))*number(case["系数"])
              and case["系数"] >= 1, "肩轴力矩不足或系数异常")
        result["负载力矩"] = torque
    for name in ("图量", "轨迹", "载荷"):
        if name not in d:
            label(d["另法或不适用"][name])
    return result


def verify(a, rows):
    from graduation_design import compare
    result = plan(a)
    for obj in a["对象"]:
        row = rows[obj]
        proof = row["机械臂复核"]
        check(proof["摘要"] == row["摘要"], "机械臂版本不符")
        label(proof["实查位置"])
        compare(result, proof["回读"], obj)
        for name in ("图量", "轨迹", "载荷"):
            if name in a["机械臂计划"]:
                label(proof["证据"][name])
