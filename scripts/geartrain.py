"""圆柱齿轮传动复算。输入单位 mm、N、MPa、kW、r/min、度。"""
import json
import sys
import math as m
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pos(*values):
    need(all(type(v) in (float, int) and m.isfinite(v) and v > 0
             for v in values), "须为有限正数 " + str(values))


def same(a, b, label):
    pos(a, b)
    need(m.isclose(a, b, rel_tol=1e-6, abs_tol=1e-7), label + f" {a} ≠ {b}")


def mesh(g, modules):
    mn, alpha, beta, x, teeth, widths = (g[k] for k in
        ("mn", "alpha", "beta", "x", "z", "width"))
    pos(mn, alpha, *teeth, *widths)
    need(mn in modules and alpha < 90 and len(teeth) == len(x) == len(widths) == 2
         and all(type(z) is int for z in teeth) and abs(beta) < 90,
         "模数、角度或齿轮副数据错误")
    need(all(type(v) in (int, float) and m.isfinite(v) for v in x), "变位系数")
    an, b = map(m.radians, (alpha, beta))
    at = m.atan(m.tan(an) / m.cos(b))
    inv = lambda a: m.tan(a) - a
    target = inv(at) + 2 * sum(x) * m.tan(an) / sum(teeth)
    pos(target)
    lo, hi = 0, m.pi/2
    for _ in range(64):
        mid = (lo + hi)/2
        if inv(mid) < target:
            lo = mid
        else:
            hi = mid
    aw = (hi + lo)/2
    d = [mn*z/m.cos(b) for z in teeth]
    a0 = sum(d)/2
    a = a0*m.cos(at)/m.cos(aw)
    same(a, g["center"], "中心距")
    short = sum(x) - (a-a0)/mn
    out, paths = [], []
    for i, z in enumerate(teeth):
        db = d[i]*m.cos(at)
        da = d[i]+2*mn*(1+x[i]-short)
        df = d[i]-2*mn*(1.25-x[i])
        pos(df, da-db, da-df)
        need(x[i] >= 1-z*m.sin(an)**2/(2*m.cos(b)**3)-1e-9,
             "当量齿数初筛有根切风险，需刀具复核")
        path = m.sqrt(da**2-db**2)/2
        need(path < a*m.sin(aw), "啮合线超界")
        paths.append(path)
        k = g["span"][i]
        need(type(k) is int and 1 <= k < z, "跨齿数")
        w = mn*m.cos(an)*(m.pi*(k-.5)+z*inv(at))+2*x[i]*mn*m.sin(an)
        pos(w)
        out.append(dict(d=d[i], db=db, da=da, df=df, span=k, W=w))
    ea = (sum(paths)-a*m.sin(aw))/(m.pi*mn*m.cos(at)/m.cos(b))
    eb = min(widths)*abs(m.sin(b))/(m.pi*mn)
    need(ea > 0 and ea+eb > 1, "重合度不足")
    return dict(i=teeth[1]/teeth[0], a=a, gears=out, transverse=ea, overlap=eb)


def strength(g, r):
    """外啮合基准式。系数须由适用方法独立求得。"""
    h = g["factors"]
    z, kh, kf = h["Z"], h["KH"], h["KF"]
    pos(*z, *kh, *kf, *h["side"])
    need(len(z)==4 and len(kh)==len(kf)==4 and len(h["side"])==len(h["Y"])==2,
         "强度系数数量")
    d, u, ft = r["gears"][0]["d"], r["i"], r["Ft"]
    b = min(g["width"])
    base = m.prod(z)*m.sqrt(ft*(u+1)*m.prod(kh)/(b*d*u))
    r["contact"] = [v*base for v in h["side"]]
    r["root"] = []
    for y in h["Y"]:
        pos(*y)
        need(len(y)==5, "齿根系数数量")
        r["root"].append(ft*m.prod(y)*m.prod(kf)/(b*g["mn"]))
    for key in ("root","contact"):
        limits = h[key]
        pos(*limits)
        need(len(limits)==2 and all(a<=b for a,b in zip(r[key],limits)), key+" 超限")


def structure(q):
    length, segments, seat, radius, chamfer, shoulder, low, high = q["geometry"]
    pos(length, *segments, seat, radius, chamfer, shoulder, low, high)
    same(sum(segments), length, "轴段长度链")
    same(seat, q["d"], "轴承内径与轴颈")
    need(radius <= chamfer and low <= shoulder <= high and shoulder > seat, "轴肩或圆角")
    b, depth, hub, endLoss, stock = q["keyway"]
    pos(b,depth,hub,stock)
    same(b,q["key"][0],"键槽名义宽")
    need(0 <= endLoss < stock <= hub and depth < seat/2, "键长或槽深")
    same(stock-endLoss,q["key"][2],"键有效长度")


def section(s, torque, rpm, hours):
    d, M, key, bearing, fatigue = (s[k] for k in ("d", "M", "key", "bearing", "fatigue"))
    width, height, length, tau, pressure = key
    C, P, p = bearing
    sa, se, ta, te, minimum = fatigue
    pos(d, width, height, length, tau, pressure, C, P, p, se, te, minimum, s["allow"])
    need(all(type(v) in (int,float) and m.isfinite(v) and v >= 0
             for v in (M, sa, ta)) and p in (3, 10/3), "弯矩、疲劳或轴承指数")
    if "geometry" in s:
        structure(s)
    force = 2000*torque/d
    stress = 1000*m.hypot(32*M, 16*m.sqrt(3)*torque)/(m.pi*d**3)
    life = 1e6*(C/P)**p/(60*rpm)
    need(life >= hours, "轴承基本额定寿命不足")
    need(stress <= s["allow"], "实心圆轴名义应力超限")
    need(m.hypot(sa/se, ta/te)*minimum <= 1, "组合疲劳安全系数不足")
    need(force/(width*length) <= tau and force/(height*length) <= pressure,
         "单平键剪切或挤压超限")
    return dict(diameter=d, life=life, stress=stress, shear=force/(width*length),
                pressure=force/(height*length))


def audit(data):
    F, v, D, motor, rpm, hours, tol, ext = (data[k] for k in
        ("F", "v", "D", "motor", "rpm", "hours", "speedTolerance", "externalRatio"))
    pos(F, v, D, motor, rpm, hours, ext, *data["modules"])
    need(type(tol) in (int,float) and 0 <= tol < 1, "速度允许误差")
    layout = data["layout"]
    need(layout in ("展开","同轴","高速分流","低速分流") and len(data["stages"]) == 2,
         "二级方案")
    eta = data["eta"]
    pos(*eta)
    need(len(eta) == 4 and max(eta) <= 1, "效率")
    n, power = rpm/ext, motor*eta[0]
    result = []
    shafts = []
    for j, stage in enumerate(data["stages"]):
        shafts.append((n, power*30000/(m.pi*n)))
        split = layout == ("高速分流","低速分流")[j]
        need(len(stage) == 1+split, "分流级或支路数量")
        group = []
        for g in stage:
            r = mesh(g, data["modules"])
            if group:
                for k in ("i", "a"):
                    same(group[0][k], r[k], "分流 "+k)
            share, factor = g["share"], g["factor"]
            pos(share, factor)
            need(factor >= 1 and (split or share == 1), "载荷比例或放大系数")
            T = shafts[-1][1]*share*factor
            r["T"] = T
            r["Ft"] = 2000*T/r["gears"][0]["d"]
            if "factors" in g:
                strength(g,r)
            else:
                # 由按标准独立计算的基准应力和固定系数按载荷折算
                for item, exp in (("contact", .5), ("root", 1)):
                    ref, stresses, limits = g[item]
                    pos(ref, *stresses, *limits)
                    need(len(stresses) == len(limits) == 2, "大小齿轮分别核强度")
                    r[item] = [s*(T/ref)**exp for s in stresses]
                    need(all(s <= lim for s, lim in zip(r[item], limits)), item+" 超限")
            group.append(r)
        same(sum(g["share"] for g in stage), 1, "支路比例和")
        result.append(group)
        n /= group[0]["i"]
        power *= eta[j+1]
    if layout == "同轴":
        same(result[0][0]["a"], result[1][0]["a"], "同轴中心距")
    shafts.append((n, power*30000/(m.pi*n)))
    actual = m.pi*D*n/60000
    need(abs(actual/v-1) <= tol+1e-12, "滚筒速度超差")
    need(power*eta[3] >= F*max(v, actual)/1000, "功率不足")
    need(len(data["shafts"]) == 3, "须逐轴复核")
    rows = []
    for s, (speed, torque) in zip(data["shafts"], shafts):
        need(s, "缺少危险截面")
        rows.append(dict(rpm=speed, T=torque, P=speed*torque*m.pi/30000,
                         checks=[section(q, torque, speed, hours) for q in s]))
    return dict(stages=result, shafts=rows, speed=actual, ratio=rpm/n,
                targetRPM=60000*v/(m.pi*D), outputTorque=F*D/2000,
                requiredMotor=F*v/(1000*m.prod(eta)))

TOPICS = "工况 效率 传动路径 齿廓与精度 接触强度 弯曲强度 轴系反力 疲劳 轴承与键 箱体与油路 装拆 总装接口 计算书".split()


def verify(data, digest=None):
    import hashlib
    out = audit(data)
    for shaft in data["shafts"]:
        need(any("geometry" in q for q in shaft), "每轴至少一处轴承及键槽对照")
    for name in ("箱底","箱壁","轴向","端盖","油位","拆卸空间"):
        actual, low, high, source = data["clearances"][name]
        need(all(type(x) in (int,float) and m.isfinite(x) for x in (actual,low,high))
             and 0 <= low <= actual <= high and source.strip(), name)
    topics = TOPICS + (["均载","相位","轴向布置"] if "分流" in data["layout"] else [])
    for name in topics:
        record = data["review"][name]
        need(record["result"] == "通过" and all(isinstance(record[k], str)
             and record[k].strip() for k in ("source","location","evidence")), name)
    files = data["files"]
    need({"计算书","装配图","零件图","模型"} <= files.keys(), "缺联查文件")
    hashes = set()
    for name, f in files.items():
        p = Path(f["path"])
        need(p.is_absolute() and p.is_file() and p.stat().st_size > 0 and
             hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"], name+" 版本")
        hashes.add(f["sha256"])
    need(len(hashes) >= 4 and (digest is None or digest in hashes), "联查文件摘要")
    fields = data["links"]
    need({"speed","shafts.2.checks.0.diameter","stages.0.0.a",
          "stages.1.0.a","stages.0.0.gears.0.d"} <= fields.keys(), "缺关键联查项")
    seen = set()
    for key, row in fields.items():
        value = out
        for part in key.split("."):
            value = value[int(part)] if isinstance(value,list) else value[part]
        need(len(row) >= 2 and set(row) <= files.keys(), "联查来源")
        for name, (measurement, location, tolerance) in row.items():
            pos(measurement, value)
            need(isinstance(location,str) and location.strip() and type(tolerance) in (float,int)
                 and 0 <= tolerance < value and abs(measurement-value) <= tolerance+1e-9,
                 name+" "+key)
            seen.add(name)
    need(seen == files.keys(), "存在未联查文件")
    return out


if __name__ == "__main__":
    try:
        data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
        need(sys.argv[2:] in ([], ["--calc"]), "参数错误")
        print(json.dumps((audit if sys.argv[2:] else verify)(data), allow_nan=False))
    except Exception as exc:
        sys.exit("核查中止 "+str(exc))
