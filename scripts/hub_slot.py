"""DXF model space, +Y hub slot, centred axial through section."""
import json
import math
import sys
from pathlib import Path

import ezdxf
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union


def check(doc, *, end, section, diameter, width, depth, length, chamfer,
          outline, hatch, tol=0.005):
    x, y = end
    u, v = section
    r, w, b, a = diameter/2, width/2, length/2, chamfer
    if not (all(math.isfinite(t) for t in (*end, *section, r,w,b,a,depth))
            and 0 < tol <= .05 and 0 < w < r and 0 <= a < min(depth,b)
            and min(depth,w,b,r-w) > 4*tol and outline and hatch):
        raise ValueError("无效尺寸、图层或精度")
    out, segments, areas, arcs = [], [], [], []
    for e in doc.modelspace():
        d = e.dxf
        if d.layer not in (outline, hatch):
            continue
        if d.layer not in doc.layers:
            out.append('缺少图层定义 '+d.layer)
            continue
        layer = doc.layers.get(d.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or d.invisible:
            continue
        k = e.dxftype()
        if d.layer == hatch and k == "HATCH":
            for p in e.paths:
                if not hasattr(p,"vertices") or any(t[2] for t in p.vertices):
                    out.append("非直边剖面需人工复核")
                    continue
                shape = Polygon([t[:2] for t in p.vertices])
                if not shape.is_valid:
                    out.append("无效剖面边界")
                else:
                    areas.append(shape)
        if d.layer != outline:
            continue
        if k == "LINE":
            segments.append(LineString([tuple(d.start)[:2],tuple(d.end)[:2]]))
        if k == "LWPOLYLINE" and not e.has_arc:
            pts = list(e.get_points("xy"))
            if len(pts)>1:
                segments.append(LineString(pts+pts[:int(e.closed)]))
        if k in ("CIRCLE","ARC") and math.hypot(d.center.x-x,d.center.y-y)<=tol:
            arcs.append(e)
    lines = unary_union(segments).buffer(tol)
    def edge(p,q,name):
        if not lines.covers(LineString([p,q])):
            out.append(name)
    for radius in sorted({r,r+a}):
        h = math.sqrt(radius**2-w**2)
        found = False
        for e in arcs:
            if abs(e.dxf.radius-radius)>tol:
                continue
            if (e.dxftype()=="ARC" and e.start_point.distance((x-w,y+h))<=tol
                    and e.end_point.distance((x+w,y+h))<=tol):
                found = True
            else:
                out.append(f"半径{radius}圆或弧穿槽或端点错误")
        if not found:
            out.append(f"缺半径{radius}开口圆弧")
    top = r+depth
    low = math.sqrt(r*r-w*w)
    high = math.sqrt((r+a)**2-w*w)
    edge((x-w,y+top),(x+w,y+top),"端面槽底")
    edge((u-b,v+top),(u+b,v+top),"纵剖槽底")
    edge((u-b+a,v+low),(u+b-a,v+low),"槽口投影")
    for s in (-1,1):
        edge((x+s*w,y+low),(x+s*w,y+top),"端面槽壁")
        edge((u+s*b,v+high),(u+s*b,v+top),"纵剖端部断线")
        if a:
            edge((u+s*b,v+high),(u+s*(b-a),v+low),"孔口倒角投影")
    if lines.intersects(box(x-w+2*tol,y+low,x+w-2*tol,y+top-2*tol)):
        out.append("槽内多余轮廓")
    fill = unary_union(areas)
    left,right = u-b+2*tol,u+b-2*tol
    if fill.intersects(box(left,v+low,right,v+top-2*tol)):
        out.append("槽腔误填剖面")
    if not fill.covers(LineString([(left,v+top+2*tol),(right,v+top+2*tol)])):
        out.append("槽底实体剖面不连续")
    return out


if __name__ == "__main__":
    args = json.loads(Path(sys.argv[2]).read_text("utf-8-sig"))
    errors = check(ezdxf.readfile(sys.argv[1]), **args)
    print(json.dumps(errors, ensure_ascii=False))
    sys.exit(bool(errors))

