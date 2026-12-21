"""建筑 DXF 局部实测、版本对照与独立专业证据核验。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import math

import ezdxf
from ezdxf.path import from_hatch, make_path
from shapely.geometry import LineString, Point, Polygon, box

CODES = dict(zip("材料 连接 开启 剖面 节点 碎线 对照 专业".split(),
                 [f"A{i:02}" for i in range(1, 9)]))


def required(req):
    return (str(req.get("专业")) in ("02", "建筑", "建筑与室内装修")
            or "建筑计划" in req or any(token in req.get("要求", "") for token in
            ("建筑施工图", "建筑详图", "楼梯详图", "楼梯间剖面", "建筑平面图", "墙身详图")))


def need(value, msg):
    if not value:
        raise ValueError(msg)


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def xy(p):
    return tuple(p)[:2]


def geom(ent, tol):
    kind = ent.dxftype()
    if kind == "HATCH":
        need(len(ent.paths) == 1 or ent.dxf.hatch_style == 0, "特殊孤岛模式须另核")
        region = Polygon()
        for path in from_hatch(ent):
            pts = list(path.flattening(tol / 8))
            need(pts and pts[0].distance(pts[-1]) <= tol, "填充边界未闭合")
            poly = Polygon([xy(v) for v in pts])
            need(poly.is_valid and poly.area > 0, "填充边界无效")
            region = region.symmetric_difference(poly)
        need(not region.is_empty, "空填充")
        return region
    if kind == "LINE":
        return LineString([xy(ent.dxf.start), xy(ent.dxf.end)])
    need(kind in ("LWPOLYLINE", "ARC", "CIRCLE"), "需展开或人工处理 " + kind)
    return LineString([xy(v) for v in make_path(ent).flattening(tol / 8)])


def signature(t):
    """按内容而非句柄配对。同一实体重编号不产生差异。"""
    def item(v):
        if isinstance(v, float):
            return round(v, 7)
        if isinstance(v, (str, int, type(None))):
            return v
        return tuple(item(x) for x in v)

    kind = t.dxftype()
    attr = t.dxfattribs()
    skip = {"owner", "handle", "material_handle", "plotstyle_handle"}
    if kind == "DIMENSION":
        skip.add("geometry")
    data = {k: item(v) for k, v in attr.items() if k not in skip}
    if kind == "LINE":
        data["ends"] = sorted([data.pop("start"), data.pop("end")])
    if kind == "HATCH":
        data["paths"] = [item(p.control_vertices()) for p in from_hatch(t)]
        data["pattern"] = t.pattern.as_list() if t.pattern else None
    elif kind == "LWPOLYLINE":
        data["vertices"] = item(t.get_points())
    elif kind == "DIMENSION":
        data["post"] = t.override().get("dimpost")
        data["factor"] = t.override().get("dimlfac")
    elif kind == "MTEXT":
        data["content"] = t.text
    return kind, getattr(t.dxf, "layer", ""), json.dumps(data, sort_keys=True, default=str, ensure_ascii=False)


def compare(before, after):
    def index(doc):
        return Counter(signature(t) for t in doc.modelspace())
    a, b = index(before), index(after)
    result = {}
    for key, diff in [("移除或修改前", a-b), ("新增或修改后", b-a)]:
        result[key] = [dict(类型=k, 图层=l, 内容=json.loads(s), 数量=n)
                       for (k, l, s), n in sorted(diff.items())]
    result["图层变化"] = sorted(k for k in set(x.dxf.name for x in before.layers)
                            | set(x.dxf.name for x in after.layers)
                            if any(k not in d.layers for d in (before, after))
                            or signature(before.layers.get(k)) != signature(after.layers.get(k)))
    result["需展开"] = [len(doc.modelspace().query("INSERT")) for doc in (before, after)]
    return json.loads(json.dumps(result, ensure_ascii=False, default=str))


def inspect(doc, rules):
    model = doc.modelspace()
    ids = {t.dxf.handle: t for t in model}
    findings, measurements = [], []
    need(isinstance(rules, list), "检查项须为数组")
    for r in rules:
        kind, name = r["类型"], r["位置"]
        need(kind in list(CODES)[:6] and name.strip(), "类型或位置无效")
        code = CODES[kind]
        tol = float(r["容差"])
        need(math.isfinite(tol) and tol > 0, "需要有依据的正容差")
        def obj(key):
            entity = ids.get(r[key])
            need(entity is not None, name + " 找不到模型空间对象 " + r[key])
            return entity

        def record(actual, ok):
            measurements.append([code, name, actual])
            if not ok:
                findings.append(f"{code} {name} {actual}")

        if kind == "材料":
            h = obj("填充")
            need(h.dxftype() == "HATCH", "材料需原生HATCH")
            need(isinstance(r["允许图案"], list) and r["允许图案"], "缺材料依据")
            area = geom(h, tol)
            record([h.dxf.pattern_name, h.dxf.pattern_scale, area.area],
                   h.dxf.pattern_name in r["允许图案"])
            if "边界" in r:
                ring = geom(obj("边界"), tol)
                need(ring.is_ring, name + " 参照边界须为闭合轮廓")
                target = Polygon(ring)
                record(["边界对称差面积", target.symmetric_difference(area).area], target.buffer(tol).covers(area)
                       and area.buffer(tol).covers(target))
            if "比例范围" in r:
                lo, hi = r["比例范围"]
                record(h.dxf.pattern_scale, 0 < lo <= h.dxf.pattern_scale <= hi)
        elif kind == "连接":
            # 两个指定端点与设计支座位置都要一致，不能只用两线相交代替。
            def end(key):
                line = obj(key)
                side = r[key+"端"]
                need(line.dxftype() == "LINE" and side in ("start", "end"), "指定直线端点")
                return Point(xy(line.dxf.get(side)))
            a, b, target = end("构件"), end("支座"), Point(r["接点"])
            distances = [a.distance(b), a.distance(target), b.distance(target)]
            record(distances, max(distances) <= tol)
        elif kind == "开启":
            arc = obj("弧")
            need(arc.dxftype() == "ARC", "需要原生开启弧")
            start, stop = Point(xy(arc.start_point)), Point(xy(arc.end_point))
            ends = [start, stop] if r["扇端"] == "start" else [stop, start]
            need(r["扇端"] in ("start", "end"), "须指定弧端")
            errors = [Point(xy(arc.dxf.center)).distance(Point(r["铰点"])),
                      abs(arc.dxf.radius - r["半径"]),
                      ends[0].distance(geom(obj("门扇"), tol)),
                      ends[1].distance(Point(r["闭合点"])),
                      ends[0].distance(Point(r["开启点"]))]
            record(errors, max(errors) <= tol)
        elif kind == "剖面":
            pt = Point(r["采样点"])
            need(r["角色"] in ("剖切", "投影", "空腔"), "不明剖面角色")
            layers = r["填充层"]
            need(isinstance(layers, list) and layers, "缺检查图层")
            areas = [geom(t, tol) for t in model.query("HATCH") if t.dxf.layer in layers]
            need(areas, "剖面图层无可检填充")
            need(all(p.boundary.distance(pt) > tol for p in areas), "采样点贴边，请复核")
            count = sum(p.contains(pt) for p in areas)
            record(count, bool(count) == (r["角色"] == "剖切"))
        elif kind == "节点":
            need(bool(r["部位"].strip()), "缺节点部位")
            need(isinstance(r["要素"], list) and r["要素"], "缺节点要素")
            zone = box(*r["范围"])
            for part in r["要素"]:
                t = ids.get(part["句柄"])
                need(t is not None, name + " 缺节点要素")
                ok = t.dxftype() == part["图元"]
                if t.dxftype() in ("TEXT", "MTEXT"):
                    ok = (ok and bool(part["文字"].strip()) and part["文字"] in t.plain_text()
                          and zone.covers(Point(xy(t.dxf.insert))))
                else:
                    ok = ok and zone.buffer(tol).covers(geom(t, tol))
                record([r["部位"], part["句柄"]], ok)
        else:
            zone = box(*r["范围"])
            need(r["短线阈值"] > 0 and r["数量上限"] >= 0, "需项目阈值")
            n = sum(1 for t in model if t.dxftype() in ("LINE", "CIRCLE")
                    and geom(t, tol).length <= r["短线阈值"] and zone.covers(geom(t, tol)))
            record(n, n <= r["数量上限"])
    return {"偏差": findings, "实测": measurements}


def read(path):
    need(Path(path).suffix.lower() == ".dxf", "先从同版DWG回读DXF")
    return ezdxf.readfile(path)


def report(path, rules, baseline=None):
    doc = read(path)
    result = inspect(doc, rules)
    result["回读摘要"] = digest(path)
    result["未展开块数"] = len(doc.modelspace().query("INSERT"))
    if baseline:
        result["原版摘要"] = digest(baseline)
        result["差异"] = compare(read(baseline), doc)
    return result


def verify(plan, review, artifact, obj):
    need(plan and review, "缺建筑计划或建筑复核")
    need(review["交付摘要"] == artifact and review["对象"] == obj, "建筑证据版本或对象不符")
    need(set(plan["范围"]) == set(CODES.values()), "须界定建筑 A01–A08")
    active = set()
    for code, scope in plan["范围"].items():
        need(isinstance(scope, str) and scope.strip(), code + " 缺范围")
        if scope.startswith("不适用："):
            need(bool(scope[4:].strip()) and code != "A08", code+" 缺理由或专业复核")
        else:
            active.add(code)
    need(active - {"A07", "A08"}, "不得略过全部构造检查")
    need(set(review["专业核查"]) == active, "建筑专业证据覆盖不全")
    for code in active:
        row = review["专业核查"][code]
        need(row["状态"] == "通过" and all(isinstance(row[k], str) and row[k].strip()
             for k in ("位置", "依据", "观察")), code+" 缺专业复核依据或观察")
    need(isinstance(plan.get("返图", False), bool), "返图须为布尔值")
    need(not plan.get("返图") or "A07" in active, "返图必须对照")
    prior = plan.get("原版")
    need(bool(prior) == ("A07" in active), "原版与对照范围不一致")
    if prior:
        need(digest(prior) == plan["原版摘要"], "原版已变化")
    rules = plan["检查项"]
    covered = {CODES[r["类型"]] for r in rules}
    need(covered <= active, "检查项与范围矛盾")
    for code in active - covered - {"A07", "A08"}:
        need(review["专业核查"][code].get("人工原因", "").strip(), code+" 未实测须说明原因")
    if prior:
        need(Path(prior).is_absolute(), "原版需绝对路径")
    need(Path(review["回读"]).is_absolute(), "回读需绝对路径")
    data = report(review["回读"], rules, prior)
    need(data == review["程序报告"], "建筑回读或程序报告已变化")
    need(not data["偏差"], "建筑实测异常 " + str(data["偏差"]))
    if data["未展开块数"] or (prior and any(data["差异"]["需展开"])):
        need(review["专业核查"]["A08"].get("块内核查", "").strip(), "缺块内核查")
    if prior:
        need(data["原版摘要"] != data["回读摘要"], "禁止用同一文件自比")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("回读")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--before")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text("utf-8-sig")) if args.plan else {}
    result = report(args.回读, plan.get("检查项", []), args.before or plan.get("原版"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(int(bool(result["偏差"])))
