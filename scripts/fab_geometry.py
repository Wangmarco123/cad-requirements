"""只读 DXF。明确支持范围，无法解析时拒绝给出完整结论。"""

import ezdxf, math, json
from pathlib import Path
from collections import Counter
from panel_cut import need, number


def load(f):
    d = ezdxf.readfile(f)
    need(d.units == 4, "输入须明确为 mm")
    return d


def contours(p):
    from shapely.geometry import LineString
    from shapely.ops import polygonize_full, unary_union
    from ezdxf.path import make_path

    d = load(p["file"])
    layers = p["layers"]
    lines = []
    seen = set()
    etch = 0
    need(
        set(layers.values()) <= {"cut", "etch"} and "cut" in layers.values(), "工序分层"
    )
    for e in d.modelspace():
        need(
            e.dxf.layer in layers
            and e.dxftype() in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE"),
            "工序层或实体不支持",
        )
        pts = list(make_path(e).flattening(number(p["sag"]), segments=8))
        need(len(pts) > 1 and all(abs(q.z) < 1e-8 for q in pts), "空或非平面")
        for u, v in zip(pts, pts[1:]):
            a, b = [(round(q.x, 8), round(q.y, 8)) for q in (u, v)]
            key = tuple(sorted((a, b)))
            need(a != b and key not in seen, "零长或重复线段")
            seen.add(key)
            if layers[e.dxf.layer] == "cut":
                lines.append(LineString([a, b]))
            else:
                etch += 1
    need(lines, "没有切割线")
    counts = Counter(pt for line in lines for pt in line.coords)
    need(set(counts.values()) == {2}, "开口或分支")
    ps, extra, dangle, bad = polygonize_full(lines)
    need(all(x.is_empty for x in (extra, dangle, bad)) and len(ps.geoms), "开口或自交")
    need(unary_union(lines).length >= sum(x.length for x in lines) - 1e-7, "重叠")
    rings = [x.exterior for x in ps.geoms]
    for i, x in enumerate(rings):
        need(x.is_simple and all(x.disjoint(y) for y in rings[:i]), "交叉或相切")
    from shapely.geometry import Polygon

    levels = [sum(Polygon(y).contains(x) for y in rings if y != x) for x in rings]
    return dict(
        loops=len(rings),
        inner=sum(i % 2 for i in levels),
        area=sum((-1) ** k * Polygon(r).area for k, r in zip(levels, rings)),
        etch_segments=etch,
    )


def snapshot(f):
    d = load(f)
    rows = []
    for e in d.modelspace():
        need(
            e.dxftype()
            in (
                "LINE",
                "CIRCLE",
                "ARC",
                "TEXT",
                "MTEXT",
                "DIMENSION",
                "LWPOLYLINE",
                "INSERT",
                "POINT",
            ),
            "未支持差异实体 " + e.dxftype(),
        )

        def attrs(a):
            return a.dxfattribs(drop={"handle", "owner"})

        r = dict(type=e.dxftype(), values=attrs(e))
        if e.dxftype() == "LWPOLYLINE":
            r["points"] = [list(x) for x in e.get_points()]
        if e.dxftype() == "INSERT":
            r["attributes"] = [attrs(a) for a in e.attribs]
        if e.dxftype() == "MTEXT":
            r["text"] = e.text
        if e.dxftype() == "DIMENSION":
            r["measurement"] = e.get_measurement()
        rows.append(json.dumps(r, sort_keys=True, default=str, ensure_ascii=False))
    return Counter(rows)


def delta(p):
    a, b = map(snapshot, [p["old"], p["new"]])
    return dict(removed=list((a - b).elements()), added=list((b - a).elements()))


def dependencies(p):
    root = Path(p["root"]).resolve()
    seen = set()
    found = set()

    def walk(f, stack):
        f = f.resolve()
        need(
            f.is_relative_to(root)
            and f not in stack
            and f.is_file()
            and f.suffix.lower() == ".dxf",
            "外参越界、循环、缺失或须原生核查",
        )
        if f in seen:
            return
        seen.add(f)
        d = load(f)
        for block in d.blocks:
            x = block.block.dxf.get("xref_path", "")
            if x:
                walk(f.parent / x, stack + [f])
            for e in block.query("INSERT"):
                name = e.dxf.name
                found.add(name)
                attrs = {a.dxf.tag: a.dxf.text.strip() for a in e.attribs}
                need(
                    len(attrs) == len(e.attribs)
                    and all(attrs.get(k) for k in p["required"].get(name, [])),
                    "块属性缺失或重名",
                )

    need(p["required"] or p.get("file"), "输入")
    walk(Path(p["file"]), [])
    need(set(p["required"]) <= found, "指定块未找到")
    import hashlib

    return {
        str(x.relative_to(root)): hashlib.sha256(x.read_bytes()).hexdigest()
        for x in sorted(seen)
    }
