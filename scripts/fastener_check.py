"""核对分组明细及实体测量。输入约定见 references/fasteners.md。"""
import json
import math
import sys
from collections import Counter


def helix(points, pitch, hand=1):
    """根部三维点，右手局部坐标。螺旋相位必须连续，不能只测同一母线。"""
    if pitch <= 0 or hand not in (-1, 1) or len(points) < 24:
        return False
    phase = []
    cells = set()
    for x, y, z in points:
        if not all(map(math.isfinite, (x, y, z))) or math.hypot(x, y) == 0:
            return False
        a = math.atan2(y, x) / math.tau % 1
        phase.append(math.tau * (z / pitch - hand * a))
        cells.add((math.floor(z / pitch), int(a * 8)))
    coverage = Counter(i for i, _ in cells)
    turns = {i for i, k in coverage.items() if k >= 7}
    return (any(i+1 in turns for i in turns) and
            math.hypot(sum(map(math.cos, phase)), sum(map(math.sin, phase))) / len(phase) >= .85)


def hexagon(vertices, width, tol):
    if len(vertices) != 6 or width <= 0:
        return False
    side = width / math.sqrt(3)
    return all(abs(math.dist(vertices[i], vertices[(i+j) % 6]) - length) <= tol
               for i in range(6) for j, length in ((1, side), (2, width), (3, 2*side)))


def check(data):
    errors = []
    actual = data["实测"]
    refs = data["原图"]
    ids = [a["编号"] for a in actual]
    if not refs or len(set(ids)) != len(ids) or not all(ids):
        errors.append("无依据或编号重复")
    if Counter(a["组"] for a in actual) != Counter({k: v["数量"] for k, v in refs.items()}):
        errors.append("分组数量不符")
    for a in actual:
        r = refs.get(a["组"])
        if not r:
            errors.append("未列明件")
            continue
        tol = r["测量容差"]
        if not (0 < tol <= .2):
            raise ValueError("检查容差须在 (0,0.2] mm")
        for key in ("直径", "长度", "厚度", "孔径", "外径"):
            if key in r and not abs(a.get(key, math.inf) - r[key]) <= tol:
                errors.append([a["编号"], key])
        if "对边" in r and not hexagon(a.get("六角截面", []), r["对边"], tol):
            errors.append([a["编号"], "六角截面"])
        if "螺距" in r:
            depth = a.get("实测牙深", [])
            if (len(depth) != r.get("端数", 1) or
                    not all(r["牙深下限"] <= x <= r["牙深上限"] for x in depth)):
                errors.append([a["编号"], "牙深"])
            ends = a.get("牙底采样", [])
            if (not a.get("实体回读") or len(ends) != r.get("端数", 1) or
                    not all(helix(e, r["螺距"], r.get("旋向", 1)) for e in ends)):
                errors.append([a["编号"], "螺旋牙型"])
    return errors


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig") as stream:
        result = check(json.load(stream))
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(bool(result))
