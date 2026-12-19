"""Compare a model cut line with transverse linework in a DXF view."""
from pathlib import Path
import json
import math
import sys


def compare(data):
    import cadquery as cq
    import ezdxf
    from geometry import model
    start,end = map(lambda v:cq.Vector(*v), data["ray"])
    ray = cq.Edge.makeLine(start,end)
    values = []
    for solid in model(data["step"]):
        common = solid.intersect(ray)
        for edge in common.Edges():
            values.extend((v.Center()-start).Length for v in edge.Vertices())
    a,b = data["view"]
    length = math.dist(a,b)
    dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
    def coords(p):
        x,y = p.x-a[0],p.y-a[1]
        return x*dx+y*dy,y*dx-x*dy
    scale = (end-start).Length/length
    marks = []
    def segments():
        for item in ezdxf.readfile(data["dxf"]).modelspace().query("LINE LWPOLYLINE"):
            if item.dxf.layer not in data["layers"]:
                continue
            if item.dxftype() == "LINE":
                yield item
            else:
                for edge in item.virtual_entities():
                    if edge.dxftype() != "LINE":
                        raise ValueError("选层含圆弧段，须另核真实弧线交点")
                    yield edge
    for line in segments():
        if line.dxf.layer not in data["layers"]:
            continue
        u,v = coords(line.dxf.start)
        w,z = coords(line.dxf.end)
        if v*z<=0 and abs(z-v)>1e-9:
            t = u-v*(w-u)/(z-v)
            if 0<=t<=length:
                marks.append(t*scale)
    def unique(seq):
        return sorted(set(round(x,6) for x in seq))
    actual,expected = unique(marks),unique(values)
    tol = float(data["tolerance"])
    if not math.isfinite(tol) or tol<0:
        raise ValueError("容差无效")
    return {"模型交点mm":expected,"图面交点mm":actual,
            "需复查":not expected or len(actual)!=len(expected) or
                   any(abs(x-y)>tol for x,y in zip(actual,expected))}


if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    result=compare(data)
    print(json.dumps(result,ensure_ascii=False))
    sys.exit(int(result["需复查"]))
