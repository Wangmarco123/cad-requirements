"""建筑平面图门轴支承与踏步穿墙初筛。仅列候选，不反推设计尺寸。"""
import math
from collections import Counter
from ezdxf.path import make_path
from shapely import LineString, Point, Polygon, STRtree


def inspect(doc, *, mm=None, reach=180, depth=15):
    factor = {4: 1, 5: 10, 6: 1000}.get(doc.units) if mm is None else mm
    if not all(type(x) in (float, int) and math.isfinite(x) and x > 0
               for x in (factor, reach, depth)):
        raise ValueError("须核实图形单位、距离和穿入深度")
    supports, solids, stairs, doors = [], [], [], []
    skipped = Counter()
    for e in doc.modelspace():
        layer, typ = e.dxf.layer.upper(), e.dxftype()
        if typ == "INSERT":
            skipped[typ] += 1
            continue
        if layer not in "WALL A-WALL 墙 墙体 COLUMN 柱 WINDOW CURTAIN 幕墙门窗 DOOR A-DOOR 门 门扇 STAIR 楼梯 楼梯栏杆".split():
            continue
        if typ not in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "SPLINE", "ELLIPSE"):
            skipped[typ] += 1
            continue
        pts = list(make_path(e).flattening(.2/factor))
        if len(pts) < 2 or any(abs(v.z)*factor > .001 for v in pts):
            skipped[typ] += 1
            continue
        g = LineString([(v.x, v.y) for v in pts])
        if layer in ("DOOR", "A-DOOR", "门", "门扇"):
            if typ == "ARC" and e.dxf.extrusion.isclose((0, 0, 1)):
                doors.append((e, Point(*e.dxf.center.xy)))
            elif typ != "LINE":
                skipped[typ] += 1
        elif layer in ("STAIR", "楼梯", "楼梯栏杆"):
            stairs.append((e, g))
        else:
            if g.is_ring:
                poly = Polygon(g)
                if layer in ("COLUMN", "柱"):
                    g = poly
                elif layer in ("WALL", "A-WALL", "墙", "墙体"):
                    # Only narrow rectangles can safely be treated as solid strips.
                    r = poly.minimum_rotated_rectangle
                    if (r.area > 0 and poly.area/r.area > .99999 and
                            min(math.dist(a,b) for a,b in zip(r.exterior.coords,
                                list(r.exterior.coords)[1:]))*factor <= 600):
                        solids.append((e, poly))
                        g = poly
            supports.append((e, g))
    hits = []
    tree = STRtree([g for _, g in supports])
    for e, p in doors:
        j = tree.nearest(p)
        dist = None if j is None else p.distance(supports[j][1])*factor
        if dist is None or dist > reach:
            hits.append(dict(类型="门轴远离支承", 图元=e.dxf.handle, 坐标=list(p.coords[0]),
                             对象=None if j is None else supports[j][0].dxf.handle, 间距毫米=dist))
    tree = STRtree([g for _, g in solids])
    for e, g in stairs:
        for j in tree.query(g):
            wall, poly = solids[j]
            inside = g.intersection(poly.buffer(-depth/factor))
            if inside.length > 0:
                hits.append(dict(类型="梯线穿入矩形墙", 图元=e.dxf.handle, 对象=wall.dxf.handle,
                                 坐标=list(inside.centroid.coords[0]), 内段毫米=inside.length*factor))
    return dict(门弧数=len(doors), 矩形墙数=len(solids), 梯线数=len(stairs),
                未展开=dict(skipped), 线索=hits)
