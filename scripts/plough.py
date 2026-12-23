"""Horizontal generatrices. Coordinates in mm, angles from travel +X in degrees."""
import hashlib
import json
import math
from pathlib import Path


def require(ok, field):
    if not ok:
        raise ValueError(field)


def number(v):
    require(type(v) in (int, float) and math.isfinite(v), "须为有限数值")
    return v


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def calculate(p):
    require(p["units"] == "mm,deg,kPa", "单位或角度基准")
    for name in ("soil", "type", "basis", "selection"):
        require(isinstance(p[name], str) and p[name].strip(), name)
    require(p["target"] in ("碎土", "翻垡") and p["target"] in p["selection"], "选型依据与目标")
    a, b, k = (number(p[key]) for key in ("depth", "width", "kPa"))
    require(min(a,b,k)>0, "工况")
    if "kgf_cm2" in p:
        require(math.isclose(number(p["kgf_cm2"])*98.0665,k,abs_tol=0.005), "比阻换算")
    knots = p["stations"]
    require(3 <= len(knots) <= 501, "控制层数")
    for row in knots:
        require(len(row)==6, "z,x,y,角度,左界,右界")
        z,x,y,angle,l,r = map(number,row)
        require(0 < angle < 90 and l <= 0 <= r and r>l, "元线角或有向边界")
    require(knots[0][0]==0 and knots[-1][0]>=a, "高度")
    angles = [v[3] for v in knots]
    require(p["extrema"] == [angles[0],min(angles),knots[angles.index(min(angles))][0],max(angles)], "角度极值或高度")
    n = p["subdivisions"]
    require(type(n) is int and 2<=n<=100 and n*len(knots)<=5000, "插值密度")
    # Explicit interpolation only. A smoothstep segment has zero end slopes.
    law=p.get("law","linear")
    require(law in ("linear","smoothstep"),"不支持的插值规律")
    lines = []
    for u,v in zip(knots,knots[1:]):
        require(v[0]>u[0], "层高非递增")
        for i in range(n):
            w=i/n
            q=w if law=="linear" else w*w*(3-2*w)
            lines.append([s+(t-s)*(q if j else w) for j,(s,t) in enumerate(zip(u,v))])
    lines.append(knots[-1])
    sections = {}
    for name,normal in (("turn",0),("crush",90),("template",number(p["blade_deg"]))):
        offsets = p["planes"][name]
        require(1<=len(offsets)<=50 and len(set(offsets))==len(offsets), name)
        require(0<=normal<180, "刃线方向")
        c,s = math.cos(math.radians(normal)), math.sin(math.radians(normal))
        sections[name] = []
        for h in offsets:
            curve = []
            for z,x,y,angle,l,r in lines:
                t = math.radians(angle)
                d = math.cos(t-math.radians(normal))
                require(abs(d)>1e-9, "截面平行元线，改用几何求交")
                q = (number(h)-x*c-y*s)/d
                curve.append([x+q*math.cos(t),y+q*math.sin(t),z] if l-1e-8<=q<=r+1e-8 else None)
            require(any(u and v for u,v in zip(curve,curve[1:])), "截面未连续命中，检查偏距或加密")
            sections[name].append(curve)
    return dict(schema="plough-1",source=digest(p),ratio=b/a,force_N=k*a*b/1000,
                lines=lines,sections=sections,blade_deg=p["blade_deg"],planes=p["planes"])


def drawing(data,path):
    import ezdxf
    doc=ezdxf.new("R2010")
    doc.units=4
    m=doc.modelspace()
    # Independent layers in local coordinates for subsequent sheet composition.
    def line(layer,points):
        if layer not in doc.layers:
            doc.layers.add(layer)
        m.add_lwpolyline(points,dxfattribs={"layer":layer})
    for name,axes in (("FRONT",(1,2)),("TOP",(0,1)),("SIDE",(0,2))):
        pairs=[]
        for z,x,y,t,l,r in data["lines"]:
            a=math.radians(t)
            pts=[(x+q*math.cos(a),y+q*math.sin(a),z) for q in (l,r)]
            pair=[(p[axes[0]],p[axes[1]]) for p in pts]
            pairs.append(pair)
            line(name,pair)
        for edge in zip(*pairs):
            line(name,edge)
    line("ANGLE",[(r[3],r[0]) for r in data["lines"]])
    m.add_polyline3d([(r[1],r[2],r[0]) for r in data["lines"]],dxfattribs={"layer":doc.layers.add("GUIDE").dxf.name})
    for name,curves in data["sections"].items():
        a=math.radians({"crush":90,"turn":0,"template":data["blade_deg"]}[name])
        for i,curve in enumerate(curves):
            pts=[]
            for p in curve+[None]:
                if p is None:
                    if len(pts)>1:
                        line(name.upper()+str(i),pts)
                    pts=[]
                else:
                    pts.append((-p[0]*math.sin(a)+p[1]*math.cos(a),p[2]))
    # Tile each view in its own space, retaining a registered family of cuts.
    from ezdxf import bbox
    left=0
    for group in ("FRONT","TOP","SIDE","GUIDE","ANGLE","TURN","CRUSH","TEMPLATE"):
        items=[e for e in m if e.dxf.layer.startswith(group)]
        box=bbox.extents(items)
        for e in items:
            e.translate(left-box.extmin.x,-box.extmin.y,0)
        left+=box.size.x+50
    doc.saveas(path)


def applies(a):
    return "犁体计划" in a or any(t in a["要求"] for t in ("犁体曲面","水平直元线","铧式犁曲面"))


def verify(a,rows):
    expected=calculate(a["犁体计划"])
    for obj,row in rows.items():
        check=row["犁体复核"]
        require(check["对象"]==obj and check["文件摘要"]==row["摘要"], "对象或版本")
        require(check["计算摘要"]==digest(expected), "曲面版本")
        for field in ("ratio","force_N"):
            require(math.isclose(number(check[field]),expected[field],rel_tol=1e-6,abs_tol=1e-5),field)
        for item in ("三视图","导向","元线角","翻土","碎土","样板","性能尺寸","图模书"):
            require(isinstance(check[item],str) and len(check[item].strip())>=8, item)


if __name__=="__main__":
    import sys
    data=calculate(json.loads(Path(sys.argv[1]).read_text("utf-8-sig")))
    out=Path(sys.argv[2])
    with out.open("x",encoding="utf8") as f:
        json.dump(data,f,allow_nan=False)
    if len(sys.argv)>3:
        require(not Path(sys.argv[3]).exists(),"输出已存在")
        drawing(data,sys.argv[3])
    print(digest(data),data["ratio"],data["force_N"])
