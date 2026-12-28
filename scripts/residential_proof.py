"""Independent geometry checks. Coordinates must share a datum and units."""
from math import isfinite, hypot, ceil
from heapq import heappush, heappop
from hashlib import sha256
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely.ops import unary_union
from shapely.prepared import prep

def fingerprint(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def paths(area,blocks,start,goals,diameter,pitch):
    """Conservative planar disk routing. A failed grid search is inconclusive."""
    if not all(isfinite(x) and x>0 for x in (diameter,pitch)) or not goals:
        raise ValueError("路径参数")
    free=area.difference(unary_union(blocks)).buffer(-diameter/2,join_style=2)
    safe=prep(free)
    if not safe.covers(Point(start)):
        return {k:None for k in goals}
    x,y=start
    def pos(i,j):return (x+i*pitch,y+j*pitch)
    waiting={k:v for k,v in goals.items() if safe.covers(Point(v))}
    result=dict.fromkeys(goals)
    dist={(0,0):0}
    prev={(0,0):None}
    queue=[(0,(0,0))]
    while queue and waiting:
        cost,key=heappop(queue)
        if cost!=dist[key]:continue
        a=pos(*key)
        for k,target in list(waiting.items()):
            if hypot(a[0]-target[0],a[1]-target[1])>pitch*2:continue
            if a!=target and not safe.covers(LineString([a,target])):continue
            chain=[target]
            q=key
            while q is not None:
                if pos(*q)!=chain[-1]:chain.append(pos(*q))
                q=prev[q]
            chain.reverse()
            simple=chain[:1]
            for t in range(1,len(chain)):
                if t==len(chain)-1 or not safe.covers(LineString([simple[-1],chain[t+1]])):
                    simple.append(chain[t])
            result[k]=simple
            del waiting[k]
        for u,v in [(1,0),(0,1),(-1,0),(0,-1)]:
            nxt=(key[0]+u,key[1]+v)
            if nxt in dist:continue
            if safe.covers(LineString([a,pos(*nxt)])):
                dist[nxt]=cost+1
                prev[nxt]=key
                heappush(queue,(cost+1,nxt))
    return result

def headroom(walk,overhead):
    """walk: (id, footprint, z), overhead: (id, footprint, (a,b,c)) for z=ax+by+c."""
    result={}
    for key,shape,z in walk:
        if key in result or not shape.is_valid or shape.area<=0 or not isfinite(z):
            raise ValueError("行走面")
        options=[]
        for name,roof,plane in overhead:
            a,b,c=plane
            if not all(isfinite(q) for q in plane):raise ValueError("面方程")
            common=shape.intersection(roof)
            if common.area<=1e-7:continue
            vertices=common.convex_hull.exterior.coords
            heights=[a*x+b*y+c-z for x,y in vertices]
            if max(heights)<=0:continue
            options.append((max(0,min(heights)),name))
        result[key]=min(options) if options else None
    return result

def openings(required,structural,tol=0.1):
    """Axis-aligned rough openings (xmin,zmin,xmax,zmax), including allowances in required."""
    if not isfinite(tol) or tol<0:raise ValueError("容差")
    def valid(v):
        return len(v)==4 and all(isfinite(x) for x in v) and v[0]<v[2] and v[1]<v[3]
    out={}
    for k,r in required.items():
        if not valid(r):raise ValueError("无效洞口")
        v=structural.get(k)
        if v is None:out[k]=None
        elif not valid(v):raise ValueError("结构数据")
        else:out[k]=[r[0]-v[0],r[1]-v[1],v[2]-r[2],v[3]-r[3]]
    return {k:None if a is None else (min(a)>=-tol,a) for k,a in out.items()}

def drainage(sources,edges,outlets):
    """Directed 3D edges. Exact junctions only. No hydraulic inference."""
    nexts={}
    for system,p,q in edges:
        p,q=tuple(p),tuple(q)
        if len(p)!=3 or len(q)!=3 or not all(isfinite(x) for x in p+q):
            raise ValueError("排水坐标")
        nexts.setdefault((system,p),set()).add(q)
    out={}
    for k,(system,p) in sources.items():
        p=tuple(p)
        seen=set()
        while (system,p) not in outlets:
            if p in seen:
                out[k]="回路"
                break
            seen.add(p)
            choices=nexts.get((system,p),set())
            if len(choices)!=1:
                out[k]="断点" if not choices else "分流待核"
                break
            q=next(iter(choices))
            if q[2]>=p[2]:
                out[k]="倒坡或平段"
                break
            p=q
        else:out[k]="到达边界"
    return out


def independent(readback,expected,extract,validate):
    """Hash-bind a separately exported file, forbid mutating it during inspection."""
    if not expected or fingerprint(readback)!=expected:
        raise ValueError("回读版本不符")
    evidence=validate(extract(readback))
    if not evidence or fingerprint(readback)!=expected:
        raise ValueError("缺复核证据或版本变化")
    return {"sha256":expected,"observations":evidence}


def reconcile_counts(observed, expected):
    """Compare by level and code. Extra levels and missing types cannot cancel."""
    from collections import Counter
    if not expected or not any(expected.values()):
        raise ValueError("缺预期清单")
    delta = {}
    for level in set(expected) | set(observed):
        items = observed.get(level, [])
        if isinstance(items, (str, bytes, dict)):
            raise ValueError("应逐实例传入编号")
        got = Counter(items)
        need = expected.get(level, {})
        for code in set(got) | set(need):
            n = need.get(code, 0)
            if type(n) is not int or n < 0 or not code:
                raise ValueError("无效数量或编号")
            if got[code] != n:
                delta[level, code] = got[code] - n
    return delta


def coverage(weights, evidence):
    """Fixed denominator. Each observation is (True/False/None, evidence locator)."""
    if not weights or set(evidence) - set(weights):
        raise ValueError("评分范围错误")
    missing, failed, passed = [], [], []
    for key, weight in weights.items():
        if type(weight) not in (float, int) or not isfinite(weight) or weight <= 0:
            raise ValueError("无效权重")
        ok, source = evidence.get(key, (None, ""))
        if ok is not None and type(ok) is not bool:
            raise ValueError("无效判定")
        if ok is None or not isinstance(source, str) or not source.strip():
            missing.append(key)
        else:
            (passed if ok else failed).append(key)
    return round(100 * sum(weights[k] for k in passed) / sum(weights.values()), 2), missing, failed
