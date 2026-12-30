"""Horizontal conveyor sizing, geometry and evidence checks. SI except mm, rpm, degrees."""
import hashlib
import json
import math as m
import sys
from pathlib import Path


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def num(v, zero=False, signed=False):
    need(type(v) in (float, int) and m.isfinite(v) and
         (signed or v > 0 or (zero and v == 0)), f"数值或单位不合法 {v!r}")
    return v


def count(v, minimum=1):
    need(type(v) is int and minimum <= v <= 1000000, f"整数范围错误 {v}")
    return v


def values(d, keys):
    return [num(d[k]) for k in keys.split()]


def chain(c):
    """Two equal sprockets, horizontal centres, no offset link."""
    p, a, roller, tip, root, clearance = values(c, "节距 中心距 滚子直径 齿顶径 齿根径 齿顶净距")
    z, links = count(c["齿数"], 3), count(c["链节数"], 4)
    diameter = p / m.sin(m.pi / z)
    need(roller < p and root < diameter < tip and a >= tip + clearance, "链轮外径、齿底或相邻净距")
    need(abs(diameter - roller - root) <= 0.01, "名义齿根径与滚子不符")
    need(links % 2 == 0 and links > z, "无过渡节须偶数节且留有直线段")
    target = (links - z) * p / 2
    travel = num(c["调整量"], True)
    need(0 <= target - a + 1e-8 and target - a + num(c["磨损余量"], True) <= travel + 1e-8,
         "链长、初装中心距或张紧储备不足")
    return {"分度圆": diameter, "名义中心距": target, "链长": links*p,
            "齿数": z, "节距": p, "链节数": links, "齿顶径": tip, "齿根径": root}


def drive(d, force, per_rev):
    speed, rpm, ratio, gear, motor, rating, service = values(
        d, "速度 电机转速 带轮速比 减速比 电机额定功率 额定输出转矩 工况系数")
    slip = num(d["滑差"], True)
    need(slip < 1 and service >= 1, "滑差或工况系数")
    eta = values(d, "带效率 减速效率 联轴效率")
    need(max(eta) <= 1, "效率越界")
    n = rpm*(1-slip)/ratio/gear
    actual = n*per_rev/60000
    tol = num(d["速度容差"], True)
    need(tol < 1 and abs(actual/speed - 1) <= tol + 1e-10, "实选速比与工作速度不符")
    power = force*max(actual, speed)/1000
    required = power/m.prod(eta)
    need(motor >= required*service, "电机容量不足")
    out = {"工作转速": n, "实际速度": actual, "有效功率": force*speed/1000,
           "设计拉力": force, "电机需求功率": required*service, "总速比": rpm/n}
    for name, rev, kw in zip(("电机", "输入", "输出", "工作"),
                             (rpm, n*gear, n, n),
                             (required, required*eta[0], power/eta[2], power)):
        torque = kw*30000/m.pi/rev
        out.update({name+"转速": rev, name+"功率": kw, name+"转矩": torque})
    need(rating >= out["输出转矩"]*service, "减速器过载")
    need(num(d["联轴器容量"]) >= out["输出转矩"]*service, "联轴器容量")
    need(num(d["许用径向力"]) >= num(d["压轴力"]), "减速器输入轴径向力")
    return out


def belt(d):
    diameter, width, load, edge, mu, wrap, slack, allowable, spacing, weight, sag = values(
        d, "滚筒直径 带宽 物料宽 单边余量 摩擦系数 包角 松边张力 许用张力 托辊间距 线重 允许垂度比")
    need(width >= load+2*edge and wrap < 360 and sag < 1, "带宽、包角或垂度")
    resistance = sum(values(d, "承载阻力 回程阻力 附加阻力"))
    f = max(num(d["拉力"]), resistance)
    tight = slack+f
    need(m.log(tight/slack) <= mu*m.radians(wrap), "防滑不足")
    need(tight <= allowable, "带强度不足")
    ratio = weight*spacing/8000/num(d["跨内最小张力"])
    need(ratio <= sag, "承载段垂度超限")
    length, strain, stroke = values(d, "带长 伸长率 行程")
    need(strain < 1 and stroke >= length*strain/2+num(d["安装储备"], True), "双股张紧行程不足")
    tension = 2*num(d["尾部单股张力"])
    need(tension <= num(d["张紧容量"]), "张紧机构容量")
    return f, m.pi*diameter, {"滚筒直径": diameter, "带宽": width, "紧边张力": tight,
        "垂度比": ratio, "张紧力": tension, "所需伸长补偿": length*strain/2, "运行阻力": resistance}


def scraper(d):
    c = d["链"]
    out = chain(c)
    p, z = c["节距"], c["齿数"]
    width, height, fill, density, v, length, line, floor, wall, drag = values(
        d, "槽宽 料高 填充率 堆密度 物料速度 输送长度 链板线质量 底摩擦 壁阻力 链摩擦")
    need(fill <= 1 and v <= num(d["速度"]), "填充率或料速")
    need(abs(length-out["名义中心距"]) <= num(d["长度容差"], True), "有效输送长度与头尾轴距不符，非全程另核")
    area = width*height*fill/1e6
    back = line*length/1000*9.80665*drag
    loaded = area*density*length/1000*9.80665*floor+wall+back
    resistance = loaded+back+num(d["附加阻力"], True)
    f = max(num(d["拉力"]), resistance)
    share, preload, limit, span, section, stress, plate = values(
        d, "重侧占比 单链预紧 单链许用力 支点跨度 截面模量 刮板许用应力 刮板宽")
    need(.5 <= share <= 1 and span <= plate, "双链载荷或刮板跨度")
    peak = f*share*num(d["工况系数"])+preload
    need(peak <= limit, "单链超载")
    interval = count(d["附件节数"])
    need(c["链节数"] % interval == 0 and num(d["左右相位差"], True) == 0, "刮板节距或相位")
    need((width-plate)/2 >= num(d["最小侧隙"]) and
         num(d["底隙"]) >= num(d["最小底隙"]), "刮板槽体间隙")
    radius = out["分度圆"]/2+num(d["附件最远距"])
    need(num(d["转弯净半径"]) >= radius+num(d["转弯余量"]), "头尾回转包络干涉")
    q = num(d["单板设计力"])
    sigma = q*span/8/section
    need(sigma <= stress and q*share <= num(d["单侧连接容量"]), "刮板弯曲或连接强度")
    out.update({"输送量": 3.6*area*density*v, "承载阻力": loaded, "回程阻力": back,
                "运行阻力": resistance, "单链最大张力": peak, "刮板应力": sigma,
                "刮板节距": interval*p, "刮板数": c["链节数"]//interval, "槽宽": width})
    return f, p*z, out


def rollers(d):
    dia, wall, pitch, short, span, modulus, point, limit, flex, friction, normal = values(
        d, "滚筒直径 壁厚 辊距 最短件长 筒跨 弹性模量 单辊载荷 许用应力 许用挠度 牵引系数 有效正压力")
    n = count(d["辊数"], 2)
    need(2*wall < dia < pitch and pitch-dia >= num(d["辊间净距"]), "滚筒相撞或壁厚错误")
    supports = min(n, m.floor(short/pitch+1e-12))
    need(supports >= count(d["最少支点"], 2), "最短件连续支承不足")
    inertia = m.pi*(dia**4-(dia-2*wall)**4)/64
    stress = point*span*dia/(8*inertia)
    deflection = point*span**3/(48*modulus*inertia)
    need(stress <= limit and deflection <= flex, "筒体强度或刚度")
    out = chain(d["链"])
    need(abs(d["链"]["中心距"]-pitch) <= 1e-6, "链轮中心距与辊距")
    need(d["链"]["调整量"] == 0, "定辊距需另核独立张紧机构")
    loads = [num(x, True) for x in d["各辊阻力"]]
    stages = d["各级链线"]
    need(len(loads) == n and len(stages) == n-1, "漏辊或漏级")
    need(friction*normal >= max(sum(loads), num(d["拉力"])), "牵引不足")
    eta, gap, capacity = values(d, "级效率 链线间距 单级许用力")
    need(eta <= 1 and gap >= num(d["链宽"])+num(d["链侧隙"]), "链线间距或效率")
    need(sum(loads) > 0, "未分配阻力")
    scale = max(1, d["拉力"]/sum(loads))
    downstream = loads[-1]*scale
    for i in reversed(range(n-1)):
        a, b = stages[i]
        num(a, signed=True)
        num(b, signed=True)
        need(abs(a-b) <= num(d["共面容差"], True), "链轮不共面")
        if i:
            need(abs(num(stages[i-1][1], signed=True)-a) >= gap, "相邻链平面干涉")
        downstream /= eta
        pull = downstream*dia*m.pi/(out["节距"]*out["齿数"])
        need(pull*num(d["工况系数"])+num(d["预紧力"], True) <= capacity, f"第{i+1}级超载")
        out[f"第{i+1}级有效链力"] = pull
        downstream += loads[i]*scale
    out.update({"滚筒直径": dia, "辊距": pitch, "辊数": n, "最少支承数": supports,
                "筒体应力": stress, "筒体挠度": deflection, "首末辊距": (n-1)*pitch})
    return downstream, m.pi*dia, out


def shaft(data):
    """Two simple bearings, point forces and couples, supports overhangs."""
    left, right = [num(v, signed=True) for v in data["支座"]]
    need(right > left, "轴承跨距")
    loads = [[num(v, signed=True) for v in row] for row in data["载荷"]]
    need(loads and any(y or z for x, y, z, t in loads), "缺集中载荷")
    need(any(t for x, y, z, t in loads) and abs(m.fsum(r[3] for r in loads)) < 1e-6, "转矩不平衡")
    rb = [-m.fsum((r[0]-left)*r[i] for r in loads)/(right-left) for i in (1, 2)]
    ra = [-m.fsum(r[i] for r in loads)-rb[i-1] for i in (1, 2)]
    loads.extend([[left, *ra, 0], [right, *rb, 0]])
    sections = {}
    for x, diameter, factor in data["截面"]:
        num(x, signed=True)
        need(x not in sections and num(factor) >= 1, "截面重复或系数")
        sections[x] = num(diameter), factor
    need(set(r[0] for r in loads) <= sections.keys(), "漏载荷或支点截面")
    rows = []
    for x, (dia, factor) in sorted(sections.items()):
        for side in ("左", "右"):
            part = [r for r in loads if r[0] < x or (r[0] == x and side == "右")]
            vy, vz, torque = [m.fsum(r[i] for r in part) for i in (1, 2, 3)]
            my, mz = [m.fsum((x-r[0])*r[i] for r in part) for i in (1, 2)]
            bending = m.hypot(my, mz)
            eq = factor*32*m.hypot(bending, m.sqrt(.75)*torque)/(m.pi*dia**3)
            rows.append([x, side, vy, vz, my, mz, bending, torque, eq])
    peak = max(rows, key=lambda r:r[-1])
    need(peak[-1] <= num(data["许用等效应力"]), "危险截面超限")
    return {"左反力": ra, "右反力": rb, "图线节点": rows, "危险截面": peak}


KINDS = {"带式": belt, "刮板链": scraper, "滚筒链": rollers}


def calculate(d):
    kind = d["设备"]
    need(kind in KINDS, "未支持的输送方式")
    need(d["直径定义"] == ("链轮分度圆" if kind == "刮板链" else "滚筒外径"), "原始直径定义冲突")
    force, advance, out = KINDS[kind](d)
    diameter = out["分度圆" if kind == "刮板链" else "滚筒直径"]
    need(abs(num(d["原始直径"])-diameter) <= num(d["直径容差"], True), "原始直径与实选不符")
    out.update(drive(d, force, advance))
    if kind == "滚筒链":
        out["末端有效功率"] = num(d["拉力"])*d["速度"]/1000
    if "轴系" in d:
        result = shaft(d["轴系"])
        torque = max(abs(row[7]) for row in result["图线节点"])
        need(m.isclose(torque, out["工作转矩"]*1000, rel_tol=.001), "轴系峰值转矩与工作轴不符")
        out.update(result)
    from conveyor_parts import parts
    parts(d, out)
    for k, v in d.items():
        if type(v) in (float, int):
            out["原始."+k] = num(v, signed=True)
    json.dumps(out, allow_nan=False)
    return out


def digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()


def applies(a):
    if "输送计划" in a or a.get("专项") == "输送机械":
        return True
    text = a.get("要求", "")
    return (a.get("专项") != "局部复绘" and
            any(x in text for x in ("带式输送机", "皮带输送机", "刮板链输送机", "滚筒链输送机",
                                   "链驱动辊道", "动力辊道", "动力滚筒输送机")) and
            any(x in text for x in ("整机设计", "课程设计", "传动系统设计", "整机计算")))


def validate(a):
    plan = a["输送计划"]
    if "另法" in plan:
        need("参数" not in plan and all(isinstance(plan["另法"][k], str) and plan["另法"][k].strip()
             for k in ("适用边界", "计算依据", "独立复算位置")), "另法缺依据")
        out = plan["另法"]["核准结果"]
    else:
        out = calculate(plan["参数"])
    need(plan["对象"] and set(plan["对象"]) == set(a["对象"]), "输送对象不全")
    for name, spec in plan["对象"].items():
        need(isinstance(spec["尺寸"], dict) and spec["尺寸"] and isinstance(spec["检查项"], list) and spec["检查项"] and len(set(spec["检查项"])) == len(spec["检查项"]) and all(isinstance(i, str) and i.strip() for i in spec["检查项"]),
             name+" 缺尺寸或检查项")
        for k, tol in spec["尺寸"].items():
            num(out[k], signed=True)
            num(tol, True)
            need(k.split(".")[-1] not in {"辊数","刮板数","齿数","链节数","最少支承数","附件节数","最少支点"} or tol == 0, "计数须精确核对")
    return out


def verify(a, rows):
    out = validate(a)
    plan = a["输送计划"]
    for name, spec in plan["对象"].items():
        row = rows[name]
        r = row["输送复核"]
        need(r["计划摘要"] == digest(plan) and r["文件摘要"] == row["摘要"], "输送复核版本不符")
        need(set(r["实测"]) == set(spec["尺寸"]) and set(r["检查"]) == set(spec["检查项"]), "输送漏项")
        for key, tol in spec["尺寸"].items():
            val = num(r["实测"][key], signed=True)
            need(abs(val-out[key]) <= tol+1e-9, name+" 偏差 "+key)
        for item in r["检查"].values():
            need(item["状态"] == "通过" and all(isinstance(item[k], str) and item[k].strip()
                 for k in ("位置", "依据", "实测")), name+" 缺结构复核")


if __name__ == "__main__":
    try:
        obj = json.loads(Path(sys.argv[1]).read_text("utf-8-sig"))
        report = ({"计划摘要": digest(obj["输送计划"]), "复算": validate(obj)}
                  if "输送计划" in obj else calculate(obj))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except Exception as exc:
        sys.exit(f"输送初筛未通过 {exc}")
