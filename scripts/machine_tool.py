"""Independent engineering screens. Units: mm, N, N m, MPa, minutes."""
from math import pi, sqrt
from machine_transmission import count, drive, need, num, series


def spindle(p):
    d, bore = num(p["D"]), num(p["d"], zero=True)
    need((d-bore)/2 >= num(p["minWall"]), "最小壁厚不足")
    inertia = pi*(d**4-bore**4)/64
    w = 2*inertia/d
    stress = 1000*sqrt((num(p["M"], zero=True)/w)**2 +
                       3*(num(p["T"], zero=True)/(2*w))**2)
    need(stress <= num(p["allow"]), "名义等效应力超限")
    result = dict(bore=bore, I=inertia, Wb=w, Wt=2*w, stress=stress)
    if "taper" in p:
        big, inverse, length, nose = map(num, p["taper"])
        need(big < nose and (nose-big)/2 >= p["minWall"], "锥口壁厚不足")
        result["usable"] = (big-bore)*inverse
        need(result["usable"] >= length-1e-9, "通孔侵入有效锥面")
    if "slots" in p:
        need(p["slots"], "缺槽段")
        for name, section in p["slots"].items():
            start, end, outside, depth = section
            num(start, zero=True)
            num(end, start)
            inner = bore
            if "taper" in p and start < length:
                inner = max(inner, big-start/inverse)
            wall = (num(outside)-inner)/2-num(depth)
            need(wall >= p["minWall"], "槽底余壁不足 "+name)
            result["wall."+name] = wall
    if "beam" in p:
        span, overhang, force, modulus, max_disp, max_slope = map(num, p["beam"])
        ei = modulus*inertia
        result.update(frontN=force*(1+overhang/span), rearN=-force*overhang/span,
                      delta=force*overhang**2*(span+overhang)/(3*ei),
                      slope=force*overhang*span/(3*ei))
        need(result["delta"] <= max_disp and result["slope"] <= max_slope,
             "端部挠度或前支点转角超限")
    if "bearing" in p:
        c, load, exp, rpm, hours = map(num, p["bearing"])
        need(exp in (3, 10/3), "轴承寿命指数")
        result["life"] = (c/load)**exp*1e6/(60*rpm)
        need(result["life"] >= hours, "基本寿命不足")
    return result


def assembly(p):
    out = {}
    for key, row in p.items():
        left, right, start, end, minimum = row
        for x in row[:4]:
            num(x, float("-inf"))
        need(right > left and end > start, "齿宽区间错误")
        out[key] = min(right, end)-max(left, start)
        need(out[key] >= num(minimum), "齿宽重合不足")
    return out


def clutch(p):
    r, R = num(p["inner"]), num(p["outer"])
    need(R > r, "摩擦环半径")
    mean = 2*(R**3-r**3)/(3*(R**2-r**2))
    pressure = num(p["force"])/(pi*(R**2-r**2))
    torque = num(p["mu"])*p["force"]*count(p["faces"])*mean/1000
    need(pressure <= num(p["pressureMax"]) and torque >= num(p["required"]),
         "比压或摩擦转矩不合格")
    if "heat" in p:
        energy, frequency, limit = map(num, p["heat"])
        need(energy*frequency/60 <= limit, "平均热功率超限")
    return dict(pressure=pressure, torque=torque)


def shift(p):
    need(p["neutral"] in p["states"], "空挡缺失")
    for key, engaged in p["states"].items():
        need(isinstance(engaged, list) and len(engaged) == int(key != p["neutral"]),
             "同组双挂或空挡错误")
    need(num(p["required"]) <= num(p["stroke"]) <= num(p["available"]), "换挡行程")
    return {"stroke": p["stroke"]}


def allowance(p):
    out = {}
    for key, row in p.items():
        kind, sizes, limits = row
        need(kind in ("OD", "ID", "face") and len(sizes) == len(limits)+1
             and limits, "尺寸链类型或步数")
        for lo, hi in sizes:
            need(num(hi, zero=True) >= num(lo, zero=True), "极限尺寸顺序")
        for i, (a, b, bounds) in enumerate(zip(sizes, sizes[1:], limits)):
            small, large = (a, b) if kind == "ID" else (b, a)
            divisor = 1 if kind == "face" else 2
            low = (large[0]-small[1])/divisor
            high = (large[1]-small[0])/divisor
            need(num(bounds[0], zero=True) <= low+1e-9 and high <= num(bounds[1])+1e-9,
                 "最坏极限余量越界 "+key)
            out[key+str(i)] = [low, high]
    return out


def route(p):
    have = set(p["initial"])
    seen = set()
    for code, use, remove, add in p["steps"]:
        need(code and code not in seen and set(use+remove) <= have,
             "工序重复或定位基准尚未形成或已移除")
        seen.add(code)
        have.difference_update(remove)
        need(not have.intersection(add), "重复形成特征")
        have.update(add)
    need(seen and have == set(p["final"]), "末态不符")
    if "cards" in p:
        need(p["cards"] == [step[0] for step in p["steps"]], "总图卡号或工序顺序错误")
    return {"steps": len(seen)}


def time_calc(p):
    out = {}
    for key, row in p.items():
        d, vc, rpm, feed, teeth, travel, passes, holes, available = row
        need(num(rpm) in available, "设备无该转速")
        out[key+".target"] = 1000*num(vc)/(pi*num(d))
        out[key+".speed"] = pi*d*rpm/1000
        out[key+".minutes"] = num(travel)*count(passes)*count(holes)/(rpm*num(feed)*count(teeth))
    return out


def fixture(p):
    out = {}
    for key, row in p.items():
        distance, tool, clamp, required = map(num, row)
        out[key] = distance-(tool+clamp)/2
        need(out[key] >= required, "刀夹净距不足")
    return out


def motion(p):
    targets = series(p["low"], p["high"], p["count"])
    q = targets[1]/targets[0]
    exponents = [0]
    for k, step, limit in p["groups"]:
        need(count(k) > 1 and q**((k-1)*count(step)) <= num(limit)+1e-10,
             "扩大组范围超限")
        exponents = [x+i*step for x in exponents for i in range(k)]
    need(sorted(exponents) == list(range(len(targets))), "结构网跳挡或重挡")
    return dict(q=q, targets=targets)


CHECKS = dict(M01=motion, M02=drive, M03=assembly, M04=spindle, M05=clutch,
              M06=shift, M07=allowance, M08=route, M09=allowance,
              M10=time_calc, M11=fixture)


def variable(case):
    from variable_drive import check
    return check(case, CHECKS)


CHECKS["V"] = variable


def calculate(plan):
    need(plan and set(plan) <= CHECKS.keys(), "机床计划缺失或未知专项")
    out = {}
    for tag, cases in plan.items():
        need(cases, "缺少工况 "+tag)
        for key, p in cases.items():
            need(p and key and "." not in key, "工况参数缺失或名称含点")
            if tag == "M02" and "motion" in p:
                targets = motion(plan["M01"][p["motion"]])["targets"]
                given = p["forward"]["targets"]
                need(len(given) == len(targets) and all(abs(a/b-1) <= num(p.get("rounding", 0), zero=True)+1e-12
                     for a, b in zip(given, targets)), "转速图目标与结构网不符")
            for field, value in CHECKS[tag](p).items():
                label = f"{tag}.{key}.{field}"
                need(label not in out, "输出标识重复")
                out[label] = value
    return out


def verify(plan, rows):
    out = calculate(plan["cases"])
    for key, case in plan["cases"].get("V", {}).items():
        from variable_drive import bind
        bind(case, rows, key)
        need(any(link[0] == "V."+key+".rangeP" and case["record"] in link[2]
                 for link in plan["links"].values()), "缺恒功率范围实测联查")
    topics = plan["reviews"]
    need(set(topics) == set(rows) and plan["links"], "机床对象或联查项缺失")
    covered = set()
    for obj, tags in topics.items():
        report = rows[obj]["机床复核"]
        need(tags and set(tags) <= plan["cases"].keys() and
             set(tags) == report["reviews"].keys(), "专项证据不全")
        covered.update(tags)
        for item in report["reviews"].values():
            need(all(isinstance(item[k], str) and item[k].strip()
                     for k in ("依据", "位置", "实测")) and item["通过"] is True, "专项未核")
    if len(rows) > 1:
        need(set().union(*(set(link[2]) for link in plan["links"].values() if len(link[2]) > 1)) == set(rows),
             "多对象缺共同联查项")
    need(covered == plan["cases"].keys(), "有工况类别未复核")
    for name, (target, tolerance, objects) in plan["links"].items():
        need(objects and len(set(objects)) == len(objects) and set(objects) <= rows.keys(),
             "联查对象错误")
        text = isinstance(target, dict)
        if text:
            expected = target["text"]
            need(isinstance(expected, str) and expected.strip() and tolerance == 0, "文字基准错误")
        else:
            expected = out[target] if isinstance(target, str) else target
        for obj in objects:
            value, location = rows[obj]["机床复核"]["values"][name]
            need(isinstance(location, str) and location.strip(), "缺实测位置")
            if text:
                need(value == expected, "图书文字不符 "+name+" "+obj)
                continue
            need(abs(num(value, float("-inf"))-num(expected, float("-inf"))) <=
                 num(tolerance, zero=True)+1e-12, "图书数据不符 "+name+" "+obj)
    return out


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    print(json.dumps(verify(data["机床计划"], data["核对"]), ensure_ascii=False, allow_nan=False))
