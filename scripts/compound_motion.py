"""Planar linkage graph, ideal transmissions and sampled extruded capsules."""
import json
from math import sin, cos, pi, asin, atan2, sqrt, hypot, isfinite, degrees
from itertools import combinations
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def positive(*numbers):
    require(all(type(x) in (float, int) and isfinite(x) and x > 0 for x in numbers), "尺寸须为有限正数")


def geneva(t, n, c, pin, width, root, hub):
    require(type(n) is int and 3 <= n <= 24, "槽数")
    positive(c, pin, width, root, hub)
    beta = pi/n
    r = c*sin(beta)
    require(width/2 > pin and hub < root-pin and root <= c-r and
            width/2 < root*sin(beta), "拨销侧隙、槽底或轮毂干涉")
    k = int((t+pi)//(2*pi))
    u = t-2*pi*k
    active = abs(u) <= pi/2-beta
    angle = -atan2(r*sin(u), c-r*cos(u)) if active else (-beta if u > 0 else beta)
    return angle-2*k*beta, active


def position(spec, t):
    p = {k: complex(*xy) for k, xy in spec["固定"].items()}
    a = {"输入": t}
    flags = {}
    for op, key, *args in spec["链"]:
        require(key not in p and key not in a, "重复节点")
        if op in ("齿轮", "开带"):
            src, i, j, r, R = args
            positive(r, R)
            c = abs(p[i]-p[j])
            require(abs(c-r-R) < 1e-6 if op == "齿轮" else c > r+R, "中心距")
            a[key] = a[src]*r/R*(-1 if op == "齿轮" else 1)
        elif op == "槽轮":
            src, i, j, n, pin, width, root, hub = args
            a[key], flags[key] = geneva(a[src], n, abs(p[i]-p[j]), pin, width, root, hub)
        elif op == "曲柄":
            src, center, r, phase = args
            positive(r)
            u = a[src]+phase*pi/180
            p[key] = p[center]+r*complex(cos(u), sin(u))
        elif op == "双杆":
            i, j, r, R, sign = args
            positive(r, R)
            v = p[j]-p[i]
            c = abs(v)
            require(abs(r-R) < c < r+R and sign in (-1, 1), "杆组不可达或奇异")
            x = (r*r-R*R+c*c)/(2*c)
            p[key] = p[i]+v/c*complex(x, sign*sqrt(r*r-x*x))
        elif op in ("滑块", "偏心凸轮"):
            i, j, axis, sign, *radii = args
            require(axis in ("x", "y") and sign in (-1, 1), "导路")
            require(len(radii) == (2 if op == "偏心凸轮" else 1), "接触参数")
            positive(*radii)
            z = 1 if axis == "x" else 1j
            v = (p[i]-p[j])/z
            require(abs(v.imag) < sum(radii), "导路无交点")
            p[key] = p[j]+z*(v.real+sign*sqrt(sum(radii)**2-v.imag**2))
        else:
            raise ValueError("未知运动副")
    return p, a, flags


def dist(a, b, c, d):
    def point(x, y, z):
        if x == y:
            return abs(x-z)
        return abs(z-x-(y-x)*max(0, min(1, ((z-x)/(y-x)).real)))
    def cross(x, y):
        return (x.conjugate()*y).imag
    v, w = b-a, d-c
    h = cross(v, w)
    if h and 0 <= cross(c-a, w)/h <= 1 and 0 <= cross(c-a, v)/h <= 1:
        return 0.
    return min(point(a,b,c), point(a,b,d), point(c,d,a), point(c,d,b))


def simulate(s):
    rpm, turns, count, limit = (s[k] for k in ("转速", "输入圈数", "每圈步数", "要求净距"))
    positive(rpm, turns, count, limit)
    require(type(turns) is int and type(count) is int and count >= 360 and turns*count <= 100000, "步数")
    bodies = s["包络"]
    require(len(bodies) >= 2, "缺包络")
    for i, j, r, lo, hi in bodies.values():
        positive(r)
        require(isfinite(lo) and isfinite(hi) and lo < hi, "轴向区间")
    exclude = set()
    for i, j, reason in s["配合"]:
        require(i in bodies and j in bodies and i != j and reason.strip(), "配合依据")
        exclude.add(frozenset((i,j)))
    pairs = {}
    for i,j in combinations(bodies, 2):
        if frozenset((i,j)) not in exclude:
            u,v,r,x,y = bodies[i]
            b,c,R,X,Y = bodies[j]
            pairs[i,j] = (u,v,b,c,r+R,max(0,x-Y,X-y))
    require(pairs, "无独立检查对")
    worst = {}
    frames = []
    for k in range(turns*count+1):
        p,a,f = position(s, 2*pi*k/count)
        require(all(isfinite(abs(z)) for z in p.values()) and all(map(isfinite,a.values())), "非有限解")
        for u,v,*_ in bodies.values():
            require(u in p and v in p, "包络缺端点")
        if not k:
            start = p
        for pair,(u,v,b,c,r,z) in pairs.items():
            gap = hypot(max(0,dist(p[u],p[v],p[b],p[c])-r),z)
            if pair not in worst or gap < worst[pair][0]:
                worst[pair] = gap, k
        frames.append([k*60/(rpm*count),{i:[v.real,v.imag] for i,v in p.items()},
                       {i:degrees(v) for i,v in a.items()},f])
    issues = [list(pair) for pair,(gap,k) in worst.items() if gap < limit-1e-9]
    require(all(abs(p[i]-v) < 1e-6 for i,v in start.items()) and
            all(abs(sin(v/2)) < 1e-6 for v in a.values()), "输入圈数未覆盖完整复位周期")
    return {"帧":frames,"问题":issues,"配合":s["配合"],
            "逐对":[[i,j,g,k] for (i,j),(g,k) in worst.items()],
            "范围":"逐帧胶囊包络，未证明帧间安全，齿面、锁止弧及接触应力另核"}


def run(path):
    return simulate(json.loads(Path(path).read_text("utf-8-sig")))
