"""原生打印局部核查。坐标按未旋转 PDF 左上角纸面毫米，实体按回读模型单位。"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import ezdxf
import pymupdf as fitz
from shapely.geometry import LineString, Polygon, box
from shapely.strtree import STRtree

K = 72 / 25.4
KINDS = ("定位", "碰撞", "填充", "线型")


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def region(coords):
    x, y, a, b = coords
    need(all(map(math.isfinite, coords)) and x < a and y < b, "检查框无效")
    return box(x, y, a, b)


def spans(page):
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                if s["text"].strip():
                    q = fitz.recover_quad(line["dir"], s)
                    yield s["text"].strip(), Polygon([(p.x/K, p.y/K) for p in (q.ul, q.ur, q.lr, q.ll)])


def strokes(page):
    for item in page.get_drawings():
        if item["type"] not in ("s", "fs"):
            continue
        for seg in item["items"]:
            if seg[0] == "l":
                yield LineString([(p.x/K, p.y/K) for p in seg[1:]])
            elif seg[0] == "re":
                yield box(*(v/K for v in seg[1])).exterior


def bounds(value, limits):
    lo, hi = limits
    need(0 <= lo <= hi and math.isfinite(hi), "区间错误")
    return lo <= value <= hi


def inspect_one(r, doc, page, words, lines):
    kind = r["类型"]
    z = region(r["区域"])
    need(box(0, 0, page.rect.width/K, page.rect.height/K).covers(z), "区域超出纸面")
    local = [(s, g) for s, g in words if z.covers(g.centroid)]
    if kind == "定位":
        hits = [g for s, g in local if s == r["文字"]]
        need(len(hits) == 1, "匹配文字数量 " + str(len(hits)))
        g = hits[0]
        x, y = r["中心"]
        error = math.hypot(g.centroid.x-x, g.centroid.y-y)
        tol = r["容差"]
        need(0 < tol < math.inf, "缺有效定位容差")
        return [round(error, 4), z.covers(g)], z.covers(g) and error <= tol
    if kind == "碰撞":
        margin = r["内缩"]
        need(local and 0 <= margin < math.inf, "缺文字或内缩无效")
        # 目标在框内，邻近对象可以在框外。索引保留同字叠印。
        tree = STRtree([g for _, g in words])
        edges = STRtree(lines)
        issues = []
        for s, g in local:
            core = g.buffer(-margin)
            need(not core.is_empty, "内缩吞没文字")
            for j in tree.query(core, predicate="intersects"):
                t, other = words[j]
                if other is not g and core.intersection(other).area > 1e-8:
                    issues.append([s, t, *map(lambda v: round(v, 2), g.centroid.coords[0])])
            if len(edges.query(core, predicate="intersects")):
                issues.append([s, "线穿字", round(g.centroid.x, 2), round(g.centroid.y, 2)])
        return [len(local), issues], not issues
    entities = {e.dxf.handle: e for e in doc.modelspace()}
    e = entities[r["句柄"]]
    layer = doc.layers.get(e.dxf.layer)
    visible = not (layer.is_off() or layer.is_frozen() or e.dxf.invisible) and bool(layer.dxf.plot)
    if kind == "填充":
        need(e.dxftype() == "HATCH", "非原生填充")
        pix = page.get_pixmap(matrix=fitz.Matrix(4, 4), colorspace=fitz.csGRAY,
                              clip=fitz.Rect(*(v*K for v in z.bounds)), alpha=False)
        ink = sum(v < 180 for v in pix.samples) / len(pix.samples)
        name, scale = e.dxf.pattern_name, e.dxf.pattern_scale
        ok = visible and name == r["图案"] and bounds(ink, r["墨占比"])
        if name != "SOLID":
            ok &= bounds(scale, r["比例"])
        return [name, scale, round(ink, 5), visible], ok
    need(kind == "线型", "未知检查类型")

    def segment(obj):
        need(obj.dxftype() in ("LINE", "LWPOLYLINE"), "仅支持直线和两点直多段线")
        if obj.dxftype() == "LINE":
            pts = [obj.dxf.start, obj.dxf.end]
        else:
            need(len(obj) == 2 and not obj.has_arc and not obj.closed, "非单直段")
            pts = list(obj.vertices_in_wcs())
        g = LineString([(p.x, p.y) for p in pts])
        need(g.length > 0, "零长线")
        return g

    a = segment(e)
    lt = e.dxf.linetype.upper()
    if lt == "BYLAYER":
        lt = layer.dxf.linetype.upper()
    weight = e.dxf.lineweight
    if weight == -1:
        weight = layer.dxf.lineweight
    need(weight >= 0 and lt != "BYBLOCK", "默认线宽或块内线型须展开实测")
    actual = [lt, weight, visible]
    ok = visible and lt == r["线型"].upper() and weight == r["线宽"]
    if "伴线" in r:
        other = entities[r["伴线"]]
        b = segment(other)
        layer2 = doc.layers.get(other.dxf.layer)
        ok &= not (layer2.is_off() or layer2.is_frozen() or other.dxf.invisible) and bool(layer2.dxf.plot)
        distances = [a.distance(b), a.hausdorff_distance(b)]
        actual.append(distances)
        ok &= all(bounds(v, r["间距"]) for v in distances)
    pieces = sum(g.intersection(z).length > .01 for g in lines)
    if "横截" in r:
        # 扫描打印像素，避免将单路径虚线的 PDF 指令数当成实际墨段数。
        (x, y), (a1, b1) = r["横截"]
        trace = LineString([(x, y), (a1, b1)])
        need(z.covers(trace) and trace.length > 0, "扫描线不在框内")
        scale = 8
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY,
                              clip=fitz.Rect(*(v*K for v in z.bounds)), alpha=False)
        n = math.ceil(trace.length*K*scale)
        bits = [pix.pixel(min(pix.width-1, int((x+(a1-x)*j/n)*K*scale)-pix.x),
                          min(pix.height-1, int((y+(b1-y)*j/n)*K*scale)-pix.y))[0] < 180
                for j in range(n+1)]
        pieces = sum(v and not prev for prev, v in zip([False]+bits, bits))
    actual.append(pieces)
    return actual, ok and bounds(pieces, r["纸面线段数"])


def report(pdf, dxf, plan):
    doc = ezdxf.readfile(dxf)
    data = {"打印摘要": digest(pdf), "回读摘要": digest(dxf), "实测": [], "偏差": [], "未核": []}
    tested = set()
    with fitz.open(pdf) as pages:
        cache = {}
        for i, r in enumerate(plan["检查项"], 1):
            try:
                n = r["页"]
                need(1 <= n <= len(pages) and r["位置"].strip(), "页码或位置无效")
                if n not in cache:
                    p = pages[n-1]
                    need(not p.rotation, "旋转页面需先统一坐标")
                    cache[n] = p, list(spans(p)), list(strokes(p))
                value, ok = inspect_one(r, doc, *cache[n])
                tested.add(r["类型"])
                data["实测"].append([i, r["类型"], r["位置"], value])
                if not ok:
                    data["偏差"].append(i)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, ZeroDivisionError) as exc:
                data["未核"].append([i, str(exc)])
    for kind in KINDS:
        if kind not in tested and not plan.get("不适用", {}).get(kind, "").strip():
            data["未核"].append([kind, "缺检查项或不适用依据"])
    if not tested:
        data["未核"].append(["范围", "没有实测"])
    return data


def verify(plan, row, path):
    pdf, dxf = Path(row["打印"]), Path(row["回读"])
    need(pdf.is_absolute() and dxf.is_absolute(), "原生打印与回读须用绝对路径")
    need(row["交付摘要"] == digest(path), "打印证据非本版")
    result = report(pdf, dxf, plan)
    key = {".pdf": "打印摘要", ".dxf": "回读摘要"}.get(path.suffix.lower())
    if key:
        need(result[key] == digest(path), "交付与实测版本不同")
    need(result == row["程序报告"] and not result["偏差"] and not result["未核"], "原生打印有偏差、未核或证据变化")
    need(all(row[k].strip() for k in ("原生软件", "打印设置", "放大观察")), "缺原生打印与放大观察")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("打印", "回读", "计划"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = report(args.打印, args.回读, json.loads(args.计划.read_text("utf-8-sig")))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(2 if result["未核"] else int(bool(result["偏差"])))
