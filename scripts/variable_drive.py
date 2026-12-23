"""Continuous spindle and manufacturing screens. rpm, kW, N, mm, s, kg m²."""
import hashlib
import math
import re
from pathlib import Path

from machine_transmission import count, need, num


def label(s):
    need(isinstance(s, str) and s.strip(), "缺标识或依据")
    return s


def same(a, b, msg):
    need(math.isclose(num(a, -math.inf), num(b, -math.inf),
                      abs_tol=1e-8, rel_tol=1e-9), msg)


def reach(p):
    """One continuous motor with constant torque below base. Ratios out/in."""
    lo, base, hi = map(num, p["motor"])
    start, knee, end = map(num, p["spindle"])
    need(lo <= base < hi and start <= knee < end, "转速范围或基速错误")
    out = dict(rangeN=end/start, rangeP=end/knee, motorP=hi/base,
               minimum=max(1, math.ceil(math.log(end/knee)/math.log(hi/base)-1e-12)))
    power, required = map(num, p["continuousKW"])
    need(isinstance(p["gears"], dict), "挡位表格式错误")
    need(p["drive"] in ("单级直驱", "机械分挡", "固定比") and p["gears"], "无级传动型式")
    gears = p["gears"]
    need((len(gears) > 1) == (p["drive"] == "机械分挡"), "挡数与型式冲突")
    prev = 0
    num(p["overlap"], zero=True)
    order = p.get("order", list(gears))
    need(isinstance(order, list) and len(order) == len(gears) and set(order) == set(gears),
         "挡序缺失或重复")
    for i, name in enumerate(order):
        gear = gears[name]
        label(name)
        eta = num(gear["eta"])
        need(eta <= 1 and eta*power >= required-1e-10, "连续功率或效率不足")
        ratio = num(gear["fixed"])
        for j, (driver, driven) in enumerate(gear["teeth"]):
            out[f"inputTorque_{name}_{j}"] = 9550*power/(base*ratio)
            ratio *= count(driver)/count(driven)
        need(math.isfinite(ratio) and ratio > 0, "传动比溢出")
        if p["drive"] == "单级直驱":
            need(not gear["teeth"] and ratio == 1, "直驱含变速副")
        a, b, c = lo*ratio, base*ratio, hi*ratio
        if not i:
            need(a <= start+1e-8 and b <= knee+1e-8, "最低速或恒功率起点不可达")
        else:
            need(c > prev and prev-b >= num(p["overlap"], zero=True)-1e-8,
                 "挡序错误、恒功率缺口或重叠不足")
        prev = c
        need(c <= num(gear["limit"])+1e-8, "挡位超速")
        for x, y in zip(gear["plot"], (a, b, c)):
            digits = gear.get("plotDigits")
            if digits is not None:
                need(type(digits) is int and 0 <= digits <= 10, "图示小数位无效")
                y = round(y, digits)
            same(x, y, "转速图端点不符")
        need(len(gear["plot"]) == 3, "转速图端点不全")
        same(gear["ratio"], ratio, "系统图传动比与实配齿数不符")
        for field, value in dict(ratio=ratio, low=a, base=b, high=c,
                                 torque=9550*power*eta/b).items():
            out[field+"_"+name] = value
    need(prev >= end-1e-8, "最高速不可达")
    return out


def layout(p):
    out = {}
    need(p["pairs"], "缺展开轴对")
    for key, pair in p["pairs"].items():
        u, v, pitch, z1, z2, distance = pair
        x, y = (p["centers"][k] for k in (u, v))
        for point in (x, y):
            need(len(point) == 2, "轴心坐标须为二维")
            for n in point:
                num(n, -math.inf)
        expected = num(pitch)*(count(z1)+count(z2))/2
        same(math.dist(x, y), expected, "轴心实际中心距错误")
        same(distance, expected, "展开中心距错误")
        out[key] = expected
    return out


def duty(p, names):
    c, target = map(num, p["rating"])
    exp = num(p["exponent"])
    need(exp in (3, 10/3) and set(p["loads"]) == names, "寿命指数或挡位不全")
    total = damage = 0
    for t, rpm, load in p["loads"].values():
        total += num(t)
        damage += t*60*num(rpm)*(num(load)/c)**exp/1e6
    same(total, 1, "时间占比和错误")
    need(damage > 0 and 1/damage >= target, "多工况基本寿命不足")
    return dict(hours=1/damage)


def brake(p):
    inertia, rpm, seconds, torque, freq, watts = map(num, p["brake"])
    omega = rpm*math.pi/30
    moment = inertia*omega/seconds + num(p["external"], zero=True)
    heat = moment*omega*seconds/2
    need(torque >= moment and heat*freq/60 <= watts, "制动力矩或平均散热不足")
    return dict(moment=moment, joules=heat)


def nc(p):
    """Explicit fixed rpm, metric linear blocks only. No modal inference."""
    label(p["control"])
    card, tool, rpm, feed = p["card"]
    label(card)
    count(tool)
    num(rpm)
    num(feed)
    need(p["units"] in ("mm/rev","mm/min") and p["offset"] and p["origin"], "缺进给单位或坐标依据")
    label(p["offset"])
    label(p["origin"])
    need(p["mode"] in ("车削直径", "铣削") and p["operation"] == card, "工序或模式错误")
    axes = "XZ" if p["mode"] == "车削直径" else "XYZ"
    lines = [s.strip().upper() for s in p["program"].splitlines() if s.strip()]
    need(len(lines) >= 6 and lines[-2:] == ["M5", "M30"], "程序结束或停转缺失")
    need(lines[0] == f"T{tool}" and lines[1] == f"S{rpm} M3", "刀号或转速与卡片不符")
    path = []
    for line in lines[2:-2]:
        words = line.split()
        need(words[0] in ("G0", "G1"), "超出直线程序子集")
        rapid = words[0] == "G0"
        if not rapid:
            need(words.pop() == f"F{feed}", "进给与卡片不符")
        need(len(words) == 1+len(axes), "坐标不完整")
        point = []
        for axis, token in zip(axes, words[1:]):
            need(re.fullmatch(axis+r"-?\d+(?:\.\d+)?", token), "坐标或地址错误")
            n = num(float(token[1:]), -math.inf)
            low, high = p["bounds"][axis]
            need(num(low, -math.inf) <= n <= num(high, -math.inf), "坐标越界")
            point.append(n)
        path.append((rapid, point))
    idx = axes.index(p["safeAxis"])
    safe = num(p["safe"], -math.inf)
    need(path[0][0] and path[-1][0] and any(not r for r, _ in path), "缺安全进退或切削")
    for i, (rapid, point) in enumerate(path):
        if rapid:
            need(point[idx] >= safe and (not i or path[i-1][1][idx] >= safe),
                 "快移端点低于安全界")
    return dict(blocks=len(path), rpm=rpm, feed=feed)


TAGS = {f"V{i:02}" for i in range(1, 19)}


def check(p, legacy):
    label(p["source"])
    need(label(p["topic"]) == p["selected"], "题号不一致")
    out = reach(p)
    names = set(p["gears"])
    skip = p["omit"]
    need(set(skip) <= {"V08", "V09", "V10", "V11", "V12", "V13", "V14",
                       "V15", "V16", "V17"} and all(label(s) for s in skip.values()),
         "不适用项或说明错误")
    for tag, fields in {"V08":["layout"], "V09":["shift"], "V10":["shaft"],
                        "V11":["bearing"], "V12":["forward","reverse","brake"],
                        "V13":["interfaces"], "V14":["stock"], "V15":["nc"],
                        "V16":["simulation"], "V17":["report"]}.items():
        need(tag not in skip or not set(fields).intersection(p), "不适用项仍有输入 "+tag)
    need(isinstance(p["mandatory"], list) and p["mandatory"], "缺任务书核查项")
    need(not (set(skip) & set(p["mandatory"])) and set(p["mandatory"]) <= TAGS,
         "任务书必核项被排除或未知")
    if "V08" not in skip:
        used = {k for gear in p["gears"].values() for k in gear["mesh"]}
        need(used == p["layout"]["pairs"].keys(), "漏核展开齿轮副")
        for gear in p["gears"].values():
            teeth = [p["layout"]["pairs"][k][3:5] for k in gear["mesh"]]
            need(teeth == gear["teeth"], "展开与传动齿数不符")
        out.update({"center_"+k: v for k, v in layout(p["layout"]).items()})
    if "V09" not in skip:
        q = p["shift"]
        legacy["M06"](q)
        engaged = [a for group in q["states"].values() for a in group]
        need(len(engaged) == len(names) and set(engaged) == names, "漏挡或重复接合")
    if "V10" not in skip:
        need(p["shaft"]["D"] > p["shaft"]["d"], "主轴孔径错误")
        need("beam" in p["shaft"], "缺刚度工况")
        out.update(legacy["M04"](p["shaft"]))
    if "V11" not in skip:
        out.update(duty(p["bearing"], names))
    if "V12" not in skip:
        out.update(brake(p))
        for side in ("forward", "reverse"):
            need("heat" in p[side], "缺离合热工况")
            out[side] = legacy["M05"](p[side])["torque"]
    if "V13" not in skip:
        need(p["interfaces"], "缺装配接口")
        for k, (part, assembly, fit, seat) in p["interfaces"].items():
            same(num(part), num(assembly), "接口公称尺寸不符 "+k)
            need(label(fit) == seat, "同侧配合标记不符")
    if "V14" not in skip:
        need(p["stock"], "缺余量")
        legacy["M07"](p["stock"])
    if "V15" not in skip:
        out.update(nc(p["nc"]))
    if "V16" not in skip:
        sim = p["simulation"]
        need("V15" not in skip and sim["operation"] == p["nc"]["operation"], "仿真工序不符")
        need(sim["required"] in ("材料去除", "整机碰撞") and
             (sim["required"] == "材料去除" or sim["type"] == "整机碰撞"), "仿真深度不足")
        need(sim["type"] in ("材料去除", "整机碰撞") and sim["alarms"] == []
             and sim["collisions"] == [] and sim["gouges"] == [], "仿真范围或异常")
        need(num(sim["residual"], zero=True) <= num(sim["allowed"], zero=True), "残余超限")
        label(sim["software"])
    if "V17" not in skip:
        report = p["report"]
        need(report["required"] and set(report["required"]) <= report["pages"].keys(),
             "说明书缺章或图")
        for page in report["pages"].values():
            count(page)
        a, b = map(count, report["length"])
        need(a <= count(report["words"]) <= b, "字数不符")
        ids = set()
        for lang in ("zh", "en"):
            refs = report[lang]
            need(type(report["min"][lang]) is int and len(refs) >= num(report["min"][lang], zero=True), "文献不足")
            for ref, page in refs:
                k = label(ref).strip().casefold()
                need(k not in ids, "文献重复")
                ids.add(k)
                count(page)
    return out


def bind(p, rows, key):
    skip = p["omit"]
    evidence = rows[p["record"]]["机床复核"]["逐项"][key]
    need(set(evidence) == TAGS-set(skip), "逐项复核范围不完整")
    for row in evidence.values():
        for field in ("依据", "位置", "实测"):
            label(row[field])
        need(row["通过"] is True, "专项未通过")

    need(set(p["versions"]) == rows.keys(), "成果版本清单不全")
    for version in p["versions"].values():
        need(label(version) == p["revision"], "成果混版")
    if "plotObject" in p:
        from drive_plot import verify
        verify(p, rows[p["plotObject"]]["文件"])
    if "V15" not in p["omit"]:
        q = p["nc"]
        data = Path(rows[q["object"]]["文件"]).read_bytes()
        need(data.decode("utf-8-sig").splitlines() == q["program"].splitlines(), "实际程序不符")
        if "V16" not in p["omit"]:
            sim = p["simulation"]
            need(sim["object"] != q["object"] and
                 hashlib.sha256(data).hexdigest() == sim["programDigest"], "仿真程序摘要不符")
            proof = Path(rows[sim["object"]]["文件"]).read_bytes()
            need(proof and proof != data and hashlib.sha256(proof).hexdigest() ==
                 sim["digest"], "仿真证据不符")
