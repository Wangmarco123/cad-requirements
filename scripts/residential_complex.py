"""异形建筑与材料、梯段、分区排水复算。长度毫米，角度为度。"""
from math import radians, sin, cos, isfinite, hypot
from shapely.geometry import Polygon, Point, LineString, mapping
from shapely.ops import unary_union
from shapely.geometry.polygon import orient


def pos(v):
    if type(v) not in (float,int) or not isfinite(v) or v<=0:
        raise ValueError("尺寸须为有限正数")
    return v


def footprint(outline, holes=()):
    p=Polygon(outline,holes)
    if not p.is_valid or p.area<=0:
        raise ValueError("轮廓交叉、内院越界或退化")
    return orient(p,sign=1)


def skins(shape, layers):
    """由外向内依次偏移，内院同时外扩。"""
    current=shape
    result=[]
    for label,t in layers:
        if not label.strip():
            raise ValueError("缺材料依据")
        q=current.buffer(-pos(t),join_style="mitre")
        if (q.is_empty or q.geom_type!="Polygon" or
                len(q.interiors)!=len(current.interiors)):
            raise ValueError("偏移导致墙肢消失、分裂或孔洞相交")
        result.append((label,current.difference(q)))
        current=q
    if not result:
        raise ValueError("缺材料层")
    return result,current


def wall_section(layers, height):
    x=0
    objects=[]
    for label,t in layers:
        if not label.strip():
            raise ValueError("材料名")
        objects.append(["剖",x,0,pos(t),pos(height)])
        x+=t
    if not x:
        raise ValueError("空构造")
    return objects,x


def steps(start, runs, target):
    """每跑分别定义方向、起点、级数、步宽、踢面；间歇平台单独核对。"""
    z=start
    edges=[]
    for xy,angle,n,b,h,width in runs:
        if type(n)!=int or n<2:
            raise ValueError("梯段级数")
        a=radians(angle)
        for i in range(n):
            x=xy[0]+i*pos(b)*cos(a)
            y=xy[1]+i*b*sin(a)
            z+=pos(h)
            edges.append(([x,y],[x-pos(width)*sin(a),y+width*cos(a)],z))
    if not edges or abs(z-target)>1e-5:
        raise ValueError("分跑标高不闭合")
    return edges


def fan(center, inner, width, walk, angles, minimum):
    """放射式扇步。返回踏步边线，沿行走圆以弦长保守复核。"""
    if not 0<walk<pos(width) or inner<0 or len(angles)<2:
        raise ValueError("行走线参数")
    result=[]
    sense=angles[-1]-angles[0]
    if not 0<abs(sense)<=360:
        raise ValueError("扇形角度范围")
    for i,theta in enumerate(angles):
        if i:
            delta=theta-angles[i-1]
            if delta*sense<=0 or abs(delta)>=180 or 2*(inner+walk)*sin(radians(abs(delta)/2))<pos(minimum):
                raise ValueError("反向或行走线踏面不足")
        a=radians(theta)
        result.append([[center[0]+r*cos(a),center[1]+r*sin(a)] for r in (inner,inner+width)])
    return result


def drainage(shape, zones, pipes):
    """分水区完整覆盖，每条折线从本区到指定落水口，逐段检查高差。"""
    if not zones or not pipes:
        raise ValueError("缺汇水区或水落口")
    total={}
    shapes=[]
    for zone in zones:
        patch=footprint(zone["外环"],zone.get("孔",[]))
        if not shape.covers(patch) or any(patch.intersection(q).area>1e-5 for q in shapes):
            raise ValueError("分区越界或重叠")
        shapes.append(patch)
        path=zone["流线"]
        outlet=zone["出口"]
        if outlet not in pipes or len(path)<2 or list(path[-1])!=list(pipes[outlet]):
            raise ValueError("未接到指定出口")
        if not patch.covers(LineString([p[:2] for p in path])):
            raise ValueError("流线穿越天井或分水线")
        for (x,y,z),(X,Y,Z) in zip(path,path[1:]):
            ratio=pos(z-Z)/pos(hypot(x-X,y-Y))
            if ratio+1e-9<pos(zone["最小坡度"]):
                raise ValueError("倒坡或坡度不足")
        total[outlet]=total.get(outlet,0)+patch.area/1e6
    if shape.symmetric_difference(unary_union(shapes)).area>1e-5 or set(total)!=set(pipes):
        raise ValueError("漏区或出口闲置")
    return total


def compute(d):
    p=footprint(d["外环"],d.get("孔",[]))
    pieces,q=skins(p,d["构造"])
    result={"平面面积":p.area/1e6,"内净面积":q.area/1e6,
            "分层":[[name,g.area/1e6] for name,g in pieces]}
    if "屋面" in d:
        roof=d["屋面"]
        rp=footprint(roof["外环"],roof.get("孔",[])) if "外环" in roof else p
        result["汇水面积"]=drainage(rp,roof["分区"],roof["水落口"])
    if "梯段" in d:
        result["梯边"]=steps(*d["梯段"])
    if "扇步" in d:
        result["扇边"]=fan(*d["扇步"])
    return result


def objects(d):
    """生成 residential_sheets 可直接绘制的模型线条。"""
    result=compute(d)
    p=footprint(d["外环"],d.get("孔",[]))
    out=[]
    for t in [0]+[v[1] for v in d["构造"]]:
        if t:
            p=p.buffer(-t,join_style="mitre")
        for ring in [p.exterior,*p.interiors]:
            out.append(["线",*map(list,ring.coords)])
    for row in result.get("梯边",[])+result.get("扇边",[]):
        out.append(["线",*row[:2]])
    for zone in d.get("屋面",{}).get("分区",[]):
        out.append(["线",*zone["外环"],zone["外环"][0]])
        out.append(["线",*[pt[:2] for pt in zone["流线"]]])
    return out
