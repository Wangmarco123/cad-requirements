"""复核人工或原生回读提取的运动简图证据，不从扫描图猜参数。"""
from hashlib import sha256
from math import dist, isfinite
from pathlib import Path

import pymupdf
from shapely.geometry import LineString, Point, box
from architect_review import panel_gate


def require(test, msg):
    if not test:
        raise ValueError(msg)


def mark(value):
    return isinstance(value, str) and bool(value.strip())


def positive(n):
    return type(n) in (int, float) and isfinite(n) and n > 0


def positions(model):
    if model is None:
        return []
    frames, fixed, rods, guides, tol = (model[k] for k in ("工位","固定点","刚杆","导轨","误差"))
    require(len(frames)>=2 and (fixed or rods or guides) and type(tol) in (int,float)
            and isfinite(tol) and tol>=0, "缺工位、约束或误差")
    first = frames[0]
    issues = []
    for n, points in enumerate(frames,1):
        require(points and points.keys()==first.keys(), "工位点号不齐")
        for name, v in points.items():
            require(mark(name) and len(v)==2 and all(type(x) in (int,float) and isfinite(x)
                    for x in v), "无效工位点")
        for k in fixed:
            if dist(points[k],first[k])>tol:
                issues.append(f"工位{n} 固定点{k}漂移")
        for a,b,length in rods:
            require(a!=b and positive(length) and length>tol, "无效杆长")
            if abs(dist(points[a],points[b])-length)>tol:
                issues.append(f"工位{n} 杆{a}-{b}长度不符")
        for slider,a,b in guides:
            require(a in fixed and b in fixed and slider not in fixed, "导轨基点须固定")
            x,y = first[a]
            dx,dy = first[b][0]-x,first[b][1]-y
            length=dist(first[a],first[b])
            require(positive(length), "导轨退化")
            u,v=points[slider]
            if abs((u-x)*dy-(v-y)*dx)/length>tol:
                issues.append(f"工位{n} 滑块{slider}偏离导轨")
    return issues


def sheet(s):
    issues = positions(s["位形"])
    parts = s["构件"]
    require(parts and all(mark(k) and mark(v) for k, v in parts.items()), "构件实例和序号不能为空")
    rows = {}
    for key, name, qty in s["明细"]:
        require(mark(key) and mark(name) and type(qty) is int and qty > 0, "明细缺项")
        if key in rows:
            issues.append("重复明细 " + key)
        rows[key] = qty
    from collections import Counter
    if Counter(parts.values()) != rows:
        issues.append("实例与明细序号或数量不符")
    src, ends = s["输入"], s["输出"]
    require(src in parts and ends and set(ends) <= parts.keys() and src not in ends, "缺输入或独立输出")
    arcs = s["传递"]
    require(arcs and all(a in parts and b in parts and a != b and mark(kind)
                         for a, b, kind in arcs), "无效传递端点或副型")
    for a, b, kind in arcs:
        if kind.strip() in ("机架", "固定支承", "交叉"):
            issues.append(f"{a}→{b} 不可由支承或图线交叉推断传力")
    seen = {src}
    for _ in parts:
        seen.update([b for a, b, _ in arcs if a in seen])
    issues.extend("输出不可达 " + end for end in sorted(set(ends) - seen))
    for k in ("运动副与支承", "工位与方向", "视图对应", "尺寸依据", "线型与图框"):
        require(mark(s["证据"][k]), "缺少复核记录 " + k)
    require(s["中心距"], "未提供可复算尺寸")
    for label, a, b, expected, tol in s["中心距"]:
        require(mark(label) and positive(expected) and type(tol) in (int, float)
                and 0 <= tol < expected and len(a) == len(b) == 2
                and all(type(v) in (int, float) and isfinite(v) for v in a+b), "中心距或公差无效")
        actual = dist(a, b)
        if abs(actual - expected) > tol:
            issues.append(f"{label} 实测{actual:g} 标注{expected:g}")
    for name, ids in s["跨视图"].items():
        require(mark(name) and len(ids) >= 2 and all(i in parts for i in ids), "视图对应缺实例")
        if len(set(ids)) != 1:
            issues.append(name + " 同件对应不一致")
    require(set(s["引线"]) == set(rows), "引线与明细不齐")
    lines = {}
    for key, (target, points, bounds) in s["引线"].items():
        require(parts.get(target) == key, "错指构件 " + key)
        line = LineString(points)
        area = box(*bounds)
        require(not line.is_closed and line.is_valid and line.is_simple and line.length > 0 and area.area > 0, "引线或目标范围无效")
        if not area.covers(Point(points[-1])):
            issues.append("引线未落到构件 " + key)
        for other, path in lines.items():
            if line.intersects(path) and not line.touches(path):
                issues.append(f"引线交叉或重合 {key}/{other}")
        for name, rect in s["避让区"].items():
            if line.intersects(box(*rect)):
                issues.append(f"引线{key}穿入{name}")
        lines[key] = line
    return issues


def evaluate(data, pdf):
    raw = Path(pdf).read_bytes()
    digest = sha256(raw).hexdigest()
    require(data["摘要"] == digest, "图纸已变更")
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        pages = [str(i+1) for i in range(len(doc))]
    require(set(data["逐页"]) == set(pages), "送审页数不符")
    problems = {i: sheet(data["逐页"][i]) for i in pages}
    require(mark(data["制图人"]), "缺制图人代号")
    panel = {}
    for who, review in data["双评"].items():
        require(mark(who) and who.strip().casefold() != data["制图人"].strip().casefold(), "制图人不能自评")
        rows = {}
        for i, (marks, notes, hold) in review["逐页"].items():
            require(len(notes) == 4 and isinstance(notes, list) and all(map(mark, notes)), "须四项评语")
            rows[i] = marks, "；".join(notes), hold
        panel[who] = review["摘要"], rows
    scores, pending = panel_gate(digest, pages, [30,30,30,10], panel, threshold=95, gap=5)
    return {"分数":scores, "问题":problems, "整改页":[i for i in pages if problems[i] or i in pending],
            "摘要":digest, "范围":"仅对提取记录和模拟评审复核，另核原生图、实际运动及签审"}
