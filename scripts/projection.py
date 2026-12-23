"""Planar mechanical outlines and plotted sheet checks. Coordinates in mm."""
import json
import math
import sys
from pathlib import Path

import ezdxf
import pymupdf
from shapely import LineString, Point, STRtree


def outlines(doc, plan):
    layers = set(plan["layers"])
    tol = float(plan["tol"])
    if not layers or not math.isfinite(tol) or tol <= 0:
        raise ValueError("必须指定轮廓层和正的有限容差")
    errors, curves, ends, ids = [], [], [], {}
    for e in doc.modelspace():
        if e.dxf.layer not in layers:
            continue
        layer = doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.invisible:
            continue
        kind = e.dxftype()
        handle = e.dxf.handle
        if kind == "LINE":
            pts = [e.dxf.start, e.dxf.end]
        elif kind in ("ARC", "CIRCLE"):
            pts = list(e.flattening(tol / 10))
        else:
            errors.append(f"{handle} {kind} 需另查")
            continue
        if any(abs(p.z) > 1e-8 for p in pts) or len(pts) < 2:
            errors.append(f"{handle} 非平面或退化")
            continue
        line = LineString([(p.x, p.y) for p in pts])
        if line.length <= tol:
            errors.append(f"{handle} 短线")
        if kind != "CIRCLE":
            for j in (0, -1):
                ends.append((len(curves), handle, Point(line.coords[j])))
        ids[handle] = len(curves)
        curves.append(line)
    if not curves:
        return errors + ["无可见轮廓"]
    tree = STRtree(curves)
    for i, handle, p in ends:
        hits = tree.query(p, predicate="dwithin", distance=tol)
        if not any(k != i and not curves[i].equals(curves[k]) for k in hits):
            errors.append(f"{handle} 孤立端点 {p.x:.6f},{p.y:.6f}")
    for a, b in plan["contacts"]:
        if a == b or a not in ids or b not in ids or curves[ids[a]].distance(curves[ids[b]]) > tol:
            errors.append(f"{a}/{b} 指定轮廓未接触或对象无效")
    return errors


def sections(doc, regions):
    """Only straight-edged, closed polyline boundaries, normal island style."""
    from shapely import Polygon, box
    errors = []
    for handle, voids, solids in regions:
        h = doc.entitydb.get(handle)
        if not h or h.dxftype() != "HATCH" or h.dxf.owner != doc.modelspace().layout_key:
            errors.append(f"{handle} 无模型剖面")
            continue
        layer = doc.layers.get(h.dxf.layer)
        if (layer.is_off() or layer.is_frozen() or not layer.dxf.plot or h.dxf.invisible
                or h.dxf.hatch_style != 0 or not h.paths or not (voids or solids)):
            errors.append(f"{handle} 不可见或需另核剖面")
            continue
        area = Polygon()
        for path in h.paths:
            if not getattr(path, "is_closed", False) or any(v[2] for v in path.vertices):
                errors.append(f"{handle} 开口或曲边须另查")
                break
            part = Polygon([v[:2] for v in path.vertices])
            if part.is_empty or not part.is_valid:
                errors.append(f"{handle} 无效边界")
                break
            area = area.symmetric_difference(part)
        else:
            for filled, probes in [(False,voids),(True,solids)]:
                for rect in probes:
                    probe = box(*rect)
                    if not probe.is_valid or probe.area <= 0:
                        raise ValueError("取样区无效")
                    diff = probe.difference(area) if filled else probe.intersection(area)
                    if diff.area > 1e-8:
                        errors.append(f"{handle} {rect} " + ("实体漏填" if filled else "填充侵入孔腔"))
    return errors


def paper(doc, page, plan):
    layout = doc.layouts.get(plan["layout"])
    d = layout.dxf_layout.dxf
    errors = []
    w, h = plan["size"]
    if not all(math.isfinite(x) and x > 0 for x in (w, h)):
        raise ValueError("无效幅面")
    if (d.plot_paper_units, d.plot_type, d.plot_rotation, d.standard_scale_type) != (1, 5, 0, 16) or not (
        d.scale_denominator > 0 and d.scale_numerator == d.scale_denominator
    ):
        errors.append("需核对毫米、布局、旋转和打印比例 1:1")
    mm = 25.4 / 72
    for name, x, y in (("DWG", d.paper_width, d.paper_height),
                       ("PDF", page.rect.width * mm, page.rect.height * mm)):
        if not (abs(x-w) < .05 and abs(y-h) < .05):
            errors.append(name + " 幅面不符")
    expected = plan["scales"]
    if not expected or not plan["segments"] or not all(math.isfinite(s) and s > 0 for s in expected):
        raise ValueError("缺少视口比例或纸面校尺")
    actual = []
    for v in layout.query("VIEWPORT"):
        if v.dxf.id == 1:
            continue
        if v.dxf.status <= 0 or v.dxf.view_height <= 0:
            errors.append("关闭或异常视口 " + v.dxf.handle)
            continue
        actual.append(v.dxf.height / v.dxf.view_height)
    if len(actual) != len(expected) or any(
        not math.isclose(a, b, rel_tol=1e-7) for a, b in zip(sorted(actual), sorted(expected))
    ):
        errors.append(f"视口比例不符 {actual}")
    lines = [(q[1], q[2]) for path in page.get_drawings() for q in path["items"] if q[0] == "l"]
    for x, y, X, Y, length, scale in plan["segments"]:
        a, b = (x, y), (X, Y)
        if not (length > 0 and scale > 0 and abs(math.dist(a,b)-length*scale) < .05):
            raise ValueError("基准线与实长、比例不符")
        def near(p, target):
            return math.dist((p.x*mm, p.y*mm), target) < .05
        if not any(near(p,a) and near(q,b) and abs(abs(q-p)*mm-length*scale) < .05
                   for pair in lines for p,q in (pair, pair[::-1])):
            errors.append(f"纸面校尺未匹配 {a} 至 {b}")
    return errors


if __name__ == "__main__":
    drawing, pdf, spec = sys.argv[1:]
    plan = json.loads(Path(spec).read_text("utf-8-sig"))
    doc = ezdxf.readfile(drawing)
    with pymupdf.open(pdf) as book:
        n = plan["page"]
        if not 1 <= n <= len(book):
            raise ValueError("页号越界")
        errors = outlines(doc, plan) + sections(doc, plan["sections"]) + paper(doc, book[n-1], plan)
    print(json.dumps(errors, ensure_ascii=False))
    sys.exit(bool(errors))
