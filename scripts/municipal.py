"""市政量值复算。输入均为同一基准下的实测或设计数据。"""
import json
import math
import sys
from pathlib import Path


def number(x):
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError("须为有限数值")
    return x


def positive(x):
    if number(x) <= 0:
        raise ValueError("长度、比例及半径须为正")
    return x


def section(values):
    if not isinstance(values, list) or not values:
        raise ValueError("缺分项")
    return sum(map(positive, values))


def calculate(kind, a):
    if not isinstance(a, list):
        raise ValueError("缺参数列表")
    if kind == "横断面":
        width, parts = a
        return [section(parts) - positive(width)]
    if kind == "桥跨":
        start, end, spans = a
        return [section(spans) - positive(number(end) - number(start))]
    for x in a:
        number(x)
    if kind == "纵坡":
        h0, h1, length = a
        return [(h1-h0)*100/positive(length)]
    if kind == "竖曲线":
        i, j, r = a
        length = positive(r)*positive(abs(j-i))/100
        return [length, length/2, length**2/(8*r)]
    if kind == "圆曲线":
        angle, r = a
        if not 0 < angle < 180:
            raise ValueError("转角超范围")
        rad = math.radians(angle)
        return [positive(r)*rad, r*math.tan(rad/2)]
    if kind == "图幅":
        x, y, w, h = map(positive, a)
        return [1000*max(x/w, y/h)]
    if kind == "竖向净距":
        upper_bottom, lower_top = a
        return [upper_bottom-lower_top]
    if kind == "坡面":
        z, dx, dy, ix, iy = a
        return [z+(dx*ix+dy*iy)/100]
    if kind == "视距":
        x, y = a
        return [positive(x), positive(y)]
    raise ValueError("未知检查类型 "+kind)


def audit(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺市政检查项")
    seen, errors, values = set(), [], {}
    for row in rows:
        key = row["编号"].strip()
        if not key or key in seen or not row["依据"].strip():
            raise ValueError("编号重复、为空或缺依据")
        seen.add(key)
        kind = row["类型"]
        result = calculate(kind, row["参数"])
        values[key] = result
        bounds = row["区间"]
        if len(bounds) != len(result):
            raise ValueError(key+" 区间数不符")
        for k, (v, (lo, hi)) in enumerate(zip(result, bounds), 1):
            if number(lo) > number(hi):
                raise ValueError(key+" 界限倒置")
            if not lo-1e-9 <= number(v) <= hi+1e-9:
                errors.append(f"{key} 第{k}项 {v:.9g} 超出 [{lo}, {hi}]")
    return values, errors


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    values, errors = audit(data)
    print(json.dumps([values, errors], ensure_ascii=False, indent=2))
    sys.exit(bool(errors))
