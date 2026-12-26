"""按源图定位的二维区域检查。结果仅供逐处核对。"""
from math import isfinite
from ezdxf.path import make_path
from shapely.geometry import LineString, box


def inspect_zones(doc, zones):
    if not isinstance(zones, list) or not zones:
        raise ValueError("须提供非空源图分区")
    rows, seen = [], set()
    for z in zones:
        key, bounds = z["编号"], z["范围"]
        if not isinstance(key, str) or not key.strip() or key in seen or not z["依据"].strip():
            raise ValueError("分区编号须唯一，须有源图依据")
        seen.add(key)
        x, y, X, Y = bounds
        if not all(type(v) in (int, float) and isfinite(v) for v in bounds) or x >= X or y >= Y:
            raise ValueError("分区坐标无效")
        area = box(x, y, X, Y)
        rules = z["图层组"]
        if not isinstance(rules, list) or not rules:
            raise ValueError("缺构件图层组")
        for rule in rules:
            layers = rule["层"]
            minimum, maximum = rule.get("最少", 0), rule.get("最多")
            if (not isinstance(layers, list) or not layers or
                    not all(isinstance(v, str) and v.strip() for v in layers) or
                    type(minimum) is not int or minimum < 0 or
                    (maximum is None and not minimum) or
                    (maximum is not None and (type(maximum) is not int or maximum < minimum))):
                raise ValueError("图层或数量约束无效")
            names = {v.casefold() for v in layers}
            hits, unknown = [], []
            for e in doc.modelspace():
                if e.dxftype() == "INSERT":
                    unknown.append(e.dxf.handle)
                    continue
                if e.dxf.layer.casefold() not in names:
                    continue
                if e.dxftype() not in ("LINE", "LWPOLYLINE", "CIRCLE", "ARC"):
                    unknown.append(e.dxf.handle)
                    continue
                points = list(make_path(e).flattening(min(X-x, Y-y)/1000, segments=8))
                if len(points) < 2 or any(abs(p.z) > 1e-8 for p in points):
                    unknown.append(e.dxf.handle)
                    continue
                g = LineString([(p.x, p.y) for p in points])
                if g.length == 0:
                    unknown.append(e.dxf.handle)
                elif area.relate_pattern(g, "1********"):
                    hits.append(e.dxf.handle)
            wrong = len(hits) < minimum or (maximum is not None and len(hits) > maximum)
            rows.append(dict(编号=key, 依据=z["依据"], 范围=bounds, 要求=rule,
                             句柄=hits, 未展开=unknown, 数量异常=wrong))
    return rows
