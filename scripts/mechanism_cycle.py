"""In-line slider cranks. Axis-aligned extrusion intervals and planar envelopes."""
from math import sin,cos,pi,hypot,sqrt,isfinite
from itertools import combinations
from shapely.geometry import Point,LineString,box
import json
from pathlib import Path


def positive(v):
    if type(v) not in (int,float) or not isfinite(v) or v<=0:
        raise ValueError("长度或速度无效")
    return v


def position(b,t):
    r,L=positive(b["r"]),positive(b["L"])
    side=b["side"]
    if L<=r or side not in (-1,1):raise ValueError("不满足整转或支路方向无效")
    u=t+b["phase"]*pi/180
    x,y=r*cos(u),r*sin(u)
    q=side*sqrt(L*L-y*y)
    return (x,y),x+q,-y-x*y/q


def check(s):
    def finite(x):
        if isinstance(x,dict):
            for v in x.values():finite(v)
        elif isinstance(x,(tuple,list)):
            for v in x:finite(v)
        elif isinstance(x,(float,int)) and (isinstance(x,bool) or not isfinite(x)):
            raise ValueError("非有限参数或布尔值")
    finite(s)
    n=s["steps"]
    if type(n)!=int or not 36<=n<=10000:raise ValueError("步数须在36至10000之间")
    speed=positive(s["rpm"])
    branches=s["branches"]
    if not branches:raise ValueError("缺执行支路")
    parts=s["parts"]
    if len(parts)<2:raise ValueError("缺干涉对")
    exclusions={}
    for a,b,why in s["contacts"]:
        k=tuple(sorted((a,b)))
        if a==b or a not in parts or b not in parts or k in exclusions or not why.strip():
            raise ValueError("配合记录无效")
        exclusions[k]=why
    limits={}
    for name,b in branches.items():
        position(b,0)
        r,L=b["r"],b["L"]
        limits[name]=dict(范围=sorted([b["side"]*L-r,b["side"]*L+r]),行程=2*r,
                          极位角=[(-b["phase"])%360,(180-b["phase"])%360])
    def body(p,t):
        role=p["role"]
        if role=="box":
            x,y,u,v=p["rect"]
            if u<=x or v<=y:raise ValueError("固定包络无效")
            return box(x,y,u,v),0,0
        if role=="disk":return Point(p["xy"]),positive(p["radius"]),0
        b=branches[p["branch"]]
        a,x,_=position(b,t)
        r,L=b["r"],b["L"]
        vmax=r+r*r/sqrt(L*L-r*r)
        if role=="slider":
            w,h=map(positive,p["size"])
            return box(x-w/2,-h/2,x+w/2,h/2),0,vmax
        obj={"arm":LineString([(0,0),a]),"rod":LineString([a,(x,0)]),
             "pin":Point(a),"wrist":Point(x,0)}[role]
        return obj,positive(p["radius"]),r if role in ("arm","pin") else vmax
    for name,b in branches.items():
        if not {"arm","rod","slider"}<={p["role"] for p in parts.values() if p.get("branch")==name}:
            raise ValueError("支路缺实体 "+name)
    for p in parts.values():
        z,Z=p["z"]
        if not all(map(isfinite,(z,Z))) or Z<=z:raise ValueError("轴向层无效")
        if not body(p,0)[0].is_valid:raise ValueError("包络无效")
    pairs={}
    gap=positive(s["clearance"])
    for a,b in combinations(sorted(parts),2):
        if (a,b) in exclusions:continue
        x,X=parts[a]["z"];y,Y=parts[b]["z"]
        dz=max(0,x-Y,y-X)
        pairs[a,b]=[dz,float("inf"),None,float("inf"),None]
    if not pairs:raise ValueError("无可检对")
    frames=[]
    for i in range(n+1):
        t=i*2*pi/n
        points={}
        for name,b in branches.items():
            (x,y),q,d=position(b,t)
            points[name]=[x,y,q,d*speed*pi/30]
        frames.append([360*i/n,60*i/n/speed,points])
        objs={name:body(p,t) for name,p in parts.items()}
        for (a,b),rec in pairs.items():
            A,r,v=objs[a];B,R,V=objs[b]
            planar=max(0,A.distance(B)-r-R)
            g=hypot(rec[0],planar)
            if g<rec[1]:rec[1:3]=[g,360*i/n]
            # Nearest sample lies within half a step. Bound motion in mm/rad.
            bound=hypot(rec[0],max(0,planar-(v+V)*pi/n))
            if bound<rec[3]:rec[3:]=[bound,i]
    out=[]
    for (a,b),(dz,g,t,lo,i) in pairs.items():
        state="接触或相交" if g==0 else "净距不足" if g<gap else "区间待细分" if lo<gap else "包络通过"
        out.append(dict(对象=[a,b],状态=state,采样最小=g,角度=t,连续下界=lo,最弱区间中心=i*360/n))
    return dict(极位=limits,周期秒=60/speed,帧=frames,逐对=out,问题=[r for r in out if r["状态"]!="包络通过"],
                约定配合=s["contacts"],范围="限定匀速共轴对心曲柄滑块及给定等截面包络，非整机实体校核")


def run(path):
    p=Path(path)
    obj=json.loads(p.read_text("utf-8-sig"),parse_constant=lambda x:positive(None))
    return check(obj)
