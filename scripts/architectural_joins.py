"""建筑二维回读接线初筛。只列线索，不自动闭合或修改图元。"""
import math
from collections import Counter
from ezdxf.path import make_path
from shapely import STRtree, LineString, Point, Polygon

LAYERS = {
    "wall": "WALL A-WALL 墙 墙体",
    "support": "COLUMN 柱 SLAB 楼板 SECTION FLOOR_EDGE 楼板边界 ROOF 屋面边界",
    "frame": "WINDOW CURTAIN 幕墙门窗 ELEV 现状建筑 周边建筑 地形道路轮廓",
    "detail": "STAIR ELEVATOR LIFT 楼梯栏杆 现状台阶",
    "opening": "DOOR OPENING 门 门扇 洞口",
}


def scan(doc, *, layers=None, mm=None, snap=1, reach=500, widths=(80, 500)):
    """Lengths in mm. Output coordinates remain in drawing units."""
    factor = {4: 1, 5: 10, 6: 1000}.get(doc.units) if mm is None else mm
    if not all(type(x) in (float, int) and math.isfinite(x) and x > 0
               for x in (factor, snap, reach, *widths)):
        raise ValueError("核实图形单位、毫米换算和筛查范围")
    low, high = widths
    if low > high or reach <= snap:
        raise ValueError("墙厚范围或探测距离无效")
    roles = {}
    mapping = {k: v.split() for k, v in LAYERS.items()} if layers is None else layers
    for role, names in mapping.items():
        if role not in LAYERS or not isinstance(names, list):
            raise ValueError("按专业角色提供图层列表")
        for name in names:
            if not name.strip() or name.casefold() in roles:
                raise ValueError("空图层或角色冲突")
            roles[name.casefold()] = role

    items, shapes, issues = [], [], []
    skipped, other = Counter(), Counter()
    for e in doc.modelspace():
        role = roles.get(e.dxf.layer.casefold())
        if e.dxftype() in ("TEXT", "MTEXT", "DIMENSION"):
            continue
        if e.dxftype() == "INSERT":
            skipped["未展开块"] += 1
        elif not role:
            other[e.dxf.layer] += 1
        elif e.dxftype() not in ("LINE", "LWPOLYLINE", "ARC", "CIRCLE"):
            skipped[e.dxftype()] += 1
        else:
            pts = list(make_path(e).flattening(0.25 / factor))
            if len(pts) < 2 or any(abs(p.z) > 1e-8 for p in pts):
                skipped["退化或非零高程"] += 1
                continue
            g = LineString([(p.x, p.y) for p in pts])
            if not g.length:
                skipped["零长度"] += 1
                continue
            items.append((e, role))
            shapes.append(g)
    tree = STRtree(shapes)
    eps, radius = snap / factor, reach / factor

    def mark(kind, j, k, p, distance):
        issues.append(dict(类型=kind, 图元=items[j][0].dxf.handle,
                           对象=items[k][0].dxf.handle, 坐标=list(p),
                           实测毫米=round(distance * factor, 5)))

    def hit(x, y, u, v, j):
        ray = LineString([(x+eps*u/4, y+eps*v/4), (x+radius*u, y+radius*v)])
        p = Point(x, y)
        hits = [(p.distance(ray.intersection(shapes[k])), int(k))
                for k in tree.query(ray, predicate="intersects") if k != j]
        return min(hits, default=(math.inf, -1))

    for j, (e, role) in enumerate(items):
        g = shapes[j]
        if e.dxftype() == "LINE":
            for k in sorted(tree.query(g, predicate="intersects")):
                target = items[k][0]
                if k >= j or target.dxftype() != "LINE" or target.dxf.layer != e.dxf.layer:
                    continue
                length = g.intersection(shapes[k]).length
                if length > eps:
                    mark("同层共线重叠", j, k, g.coords[0], length)
        if role == "opening":
            continue
        if not g.is_closed and role in ("wall", "frame", "detail", "support"):
            for p, q in ((g.coords[0], g.coords[1]), (g.coords[-1], g.coords[-2])):
                P = Point(p)
                if any(k != j for k in tree.query(P, predicate="dwithin", distance=eps)):
                    continue
                length = math.dist(p, q)
                if not length:
                    continue
                d, k = hit(*p, (p[0]-q[0])/length, (p[1]-q[1])/length, j)
                if eps < d <= radius and items[k][1] != "opening":
                    mark("端点延长相交", j, k, p, d)
        if role != "wall" or e.dxftype() not in ("LINE", "LWPOLYLINE"):
            continue
        if e.dxftype() == "LWPOLYLINE" and e.has_arc:
            skipped["弧段墙未测封头"] += 1
            continue
        for p, q in zip(g.coords, list(g.coords)[1:]):
            length = math.dist(p, q)
            if not low <= length*factor <= high:
                continue
            u, v = (p[1]-q[1])/length, (q[0]-p[0])/length
            for a, b in ((u, v), (-u, -v)):
                # Both jamb edges must actually run back from the candidate end.
                back = min(length/3, 40/factor)
                if not all(any(items[k][1] == "wall" for k in tree.query(
                        Point(x-a*back, y-b*back), predicate="dwithin", distance=eps))
                           for x, y in (p, q)):
                    continue
                (d, k), (f, t) = [hit(x, y, a, b, j) for x, y in (p, q)]
                if min(d, f) <= eps or max(d, f) > radius or abs(d-f) > length:
                    continue
                if any(items[z][1] not in ("wall", "support", "frame") for z in (k, t)):
                    continue
                area = Polygon([p, q, (q[0]+a*f, q[1]+b*f), (p[0]+a*d, p[1]+b*d)])
                if any(items[z][1] == "opening" for z in tree.query(
                        area, predicate="dwithin", distance=eps)):
                    continue
                inner = area.buffer(-eps/2)
                if any(shapes[z].intersects(inner) or
                       (shapes[z].is_ring and Polygon(shapes[z]).covers(area.centroid))
                       for z in tree.query(area)):
                    continue
                if any(any(z != j and shapes[z].distance(Point(x+a*r/2,y+b*r/2)) < eps/4
                           for z in tree.query(area))
                       for (x, y), r in ((p,d),(q,f))):
                    continue
                mark("封头双边脱接候选", j, k, p, d)
                issues[-1].update(另一端=list(q), 另一对象=items[t][0].dxf.handle,
                                  另一间距毫米=round(f*factor, 5))
    return dict(范围="模型空间二维初筛，未判定构造合格", 毫米系数=factor,
                实测图元数=len(items), 未展开=dict(skipped), 未映射图层=dict(other),
                线索=issues)
