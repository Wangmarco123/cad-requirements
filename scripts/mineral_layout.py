"""选矿布置独立量测表初筛。"""
import json
import math
import sys
from pathlib import Path


def num(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("缺有效数值")
    return x


def rect(r):
    a, b, c, d = map(num, r)
    if a >= c or b >= d:
        raise ValueError("矩形端点错误")
    return a, b, c, d


def contains(a, b):
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def audit(data):
    errors = []
    tol = num(data["误差"])
    ids = data["清单"]
    if tol < 0 or not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
        raise ValueError("核对误差与设备清单")
    if not isinstance(data["图幅"], dict) or not data["图幅"]:
        raise ValueError("缺图幅")

    def compare(label, measured, expected):
        if abs(num(measured) - num(expected)) > tol:
            errors.append(f"{label} 实测 {measured}，应为 {expected}")

    for key in sorted(set(ids) ^ set(data["设备"])):
        errors.append(f"{key} 清单与量测位号不符")
    for key, row in data["设备"].items():
        floor = num(data["楼面"][row["层"]])
        x, y = row["平面"]
        supports = {}
        for view, pos in (("纵", x), ("横", y)):
            v = row[view]
            tag = f"{key} {view} "
            compare(tag+"定位", v["定位"], pos)
            compare(tag+"楼面", v["楼面"], floor)
            compare(tag+"标高", v["标高"], floor)
            if not v["支承"]:
                errors.append(tag+"缺支承")
            for side, values in v["支承"].items():
                base, top, foot, height = map(num, values)
                name = tag+side
                if height < 0 or top < base:
                    errors.append(name+"垫高方向错误")
                compare(name+"落地", base, v["楼面"])
                compare(name+"垫高", top-base, height)
                compare(name+"支脚", foot, top)
                compare(name+"跨图垫高", height, supports.setdefault(side, height))
    for key, sheet in data["图幅"].items():
        window, frame, area, body, title = [rect(sheet[k]) for k in
                                            ("窗口","图框","可用区","主体","标题栏")]
        if not contains(window, frame):
            errors.append(key+"打印裁框")
        if not (contains(frame, title) and contains(frame, area) and contains(area, body)):
            errors.append(key+"越界")
        if all(body[i] < title[i+2] and title[i] < body[i+2] for i in (0, 1)):
            errors.append(key+"主体压标题栏")
        for i, direction in enumerate("水平 垂直".split()):
            delta = (body[i]+body[i+2]-area[i]-area[i+2])/2
            if abs(delta) > num(sheet["偏心限值"]):
                errors.append(f"{key}{direction}偏心 {delta:g} mm")
    return errors


if __name__ == "__main__":
    try:
        issues = audit(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (LookupError, TypeError, ValueError, AttributeError, OSError, OverflowError) as exc:
        sys.exit(f"量测资料不完整或格式错误 {exc}")
    print("\n".join(issues) or "所填量测项未发现超差，仍需原图与打印复核")
    sys.exit(int(bool(issues)))
