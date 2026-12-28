"""建筑联查。输入均为同一单位、已变换到同一局部坐标的实测数据。"""
from math import isfinite, radians, cos, sin, ceil
from shapely.geometry import LineString, Polygon
from collections import Counter

WEIGHTS={"尺寸":20,"引线":15,"构件":15,"功能":15,"几何":20}

def dimension_key(a,b,tol=0.1):
    if not isfinite(tol) or tol<=0 or a==b:
        raise ValueError("无效精度或基准")
    return tuple(sorted(tuple(round(v/tol) for v in p) for p in (a,b)))

def missing(expected,measured):
    return list((Counter(expected)-Counter(measured)).elements())

def agrees(master,actual,tol=0.1):
    return bool(master) and len(master)==len(actual) and isfinite(tol) and tol>=0 and all(
        isfinite(x) and isfinite(y) and abs(x-y)<=tol for x,y in zip(master,actual))

def swing(center,r,start,sweep,obstacles):
    if not 0<abs(sweep)<=180 or not isfinite(r) or r<=0:
        raise ValueError("门扇扫掠参数")
    n=ceil(abs(sweep))
    radius=r/cos(radians(sweep/(2*n)))
    arc=[radians(start+sweep*i/n) for i in range(n+1)]
    zone=Polygon([center]+[(center[0]+radius*cos(t),center[1]+radius*sin(t)) for t in arc])
    return [name for name,shape in obstacles.items() if zone.intersection(shape).area>1e-6]

def conflicts(path,others,protected):
    line=LineString(path)
    if not line.is_simple or line.length==0:
        raise ValueError("引线路径无效")
    return [k for k,g in others.items() if line.crosses(g) or line.intersection(g).length>1e-6]+[
        k for k,g in protected.items() if line.intersection(g).length>1e-6]

def route(path,others,protected,limits,step,tries=12):
    """保留首尾，优先原线。无无冲突解时原样返回并列出问题。"""
    if not isfinite(step) or step<=0:
        raise ValueError("引线搜索步长")
    bad=conflicts(path,others,protected)
    if not bad:
        return path,[]
    (x,y),(u,v)=path[0],path[-1]
    options=[]
    for i in range(1,tries+1):
        for s in (1,-1):
            for f in (.25,.5,.75):
                q=(x+f*(u-x),y+f*(v-y)+i*step*s)
                trial=[path[0],q,path[-1]]
                g=LineString(trial)
                if g.is_simple and limits.covers(g):
                    options.append((g.length,trial))
    for _,trial in sorted(options):
        if not conflicts(trial,others,protected):
            return trial,[]
    return path,bad

def assess(layout,checks):
    """缺证据用 None，明确不适用才排除。返回已核得分、权重覆盖及问题。"""
    if not 0<=layout<=100 or set(checks)-WEIGHTS.keys():
        raise ValueError("评分类别")
    points=layout*.15
    weight=15
    issues=[]
    for k,w in WEIGHTS.items():
        items=checks.get(k,{})
        if not items:
            continue
        for name,ok in items.items():
            if ok is not None and type(ok) is not bool:
                raise TypeError(name)
            if ok is not None:
                weight+=w/len(items)
                points+=w*ok/len(items)
            if not ok:
                issues.append((k,name,"缺证" if ok is None else "未通过"))
    return round(points*100/weight,1),round(weight,2),issues

def repair(inspect,build,actions):
    """只生成新候选，拒绝新增失败、漏项和无改善；原图由外部只读保存。"""
    before=inspect()
    keys={(k,n) for k,v in before.items() for n in v}
    plan={p:actions[p] for p in keys if before[p[0]][p[1]] is False and p in actions}
    if not plan:
        return None,{}
    new,after=build(plan)
    if {(k,n) for k,v in after.items() for n in v}!=keys:
        raise ValueError("复检范围变化")
    for k,n in keys:
        if (before[k][n] is True or (k,n) in plan) and after[k][n] is not True:
            raise ValueError("整改未闭合或引入新问题")
    return new,plan
