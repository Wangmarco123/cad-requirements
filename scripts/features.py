"""Checks for DXF mechanism sketches and measured section intervals."""
import math
import re
from collections import Counter


def drawing(m):
    texts = [e.dxf.text for e in m.query("TEXT")]
    notes = "\n".join(texts)
    issues = []
    circles = list(m.query("CIRCLE"))
    dims = list(m.query("DIMENSION"))
    factors = {abs(d.override().get("dimlfac",1)) for d in dims if d.dimtype in (0,1)}
    if len(factors)!=1:
        if "曲柄半径" in notes:
            issues.append("曲柄检查缺统一可用尺寸倍率，须分视图复核")
        return issues
    scale = factors.pop()
    holes = Counter()
    for n, dia in re.findall(r"(\d+)\s*[-×x]\s*(?:%%[cC]|[ΦφØ])(\d+(?:\.\d+)?)", notes):
        holes[float(dia)] += int(n)
    for dia,count in holes.items():
        found = sum(abs(c.dxf.radius*2*scale-dia)<.01 for c in circles)
        if found != count:
            issues.append(f"成组直径 {dia:g} 标注共{count}，全模型直接圆{found}，复查投影、重复视图与块")
    for radius in re.findall(r"曲柄半径\s*(\d+(?:\.\d+)?)",notes):
        pairs = []
        for line in m.query("LINE"):
            ends = []
            for p in [line.dxf.start,line.dxf.end]:
                candidates = [c for c in circles if c.dxf.layer==line.dxf.layer
                              and abs(c.dxf.center.distance(p)-c.dxf.radius) <= .1*c.dxf.radius]
                if len(candidates)!=1:
                    break
                ends.append(candidates[0])
            if len(ends)==2 and ends[0]!=ends[1]:
                a,b = [c.dxf.center for c in ends]
                length = a.distance(b)*scale
                if abs(length-float(radius)) <= .02:
                    pairs.append((a,b))
        if len(pairs)!=1:
            issues.append(f"曲柄半径 {radius} 匹配铰点连线 {len(pairs)} 条，复查铰点、连杆与比例")
        else:
            a,b=pairs[0]
            angle = re.search(r"导杆摆角\s*±\s*([\d.]+)°",notes)
            if angle:
                found = []
                for line in m.query("LINE"):
                    points = (line.dxf.start,line.dxf.end)
                    for fixed,pin in ((a,b),(b,a)):
                        for c in circles:
                            pivot = c.dxf.center
                            if c.dxf.layer!=line.dxf.layer or pivot in (a,b):
                                continue
                            if not any(abs(pin.distance(p)-c.dxf.radius)<.1*c.dxf.radius and
                                       abs(pivot.distance(q)-c.dxf.radius)<.1*c.dxf.radius
                                       for p,q in (points,points[::-1])):
                                continue
                            # A slot continues beyond the sliding pin.
                            if not any((pin-pivot).normalize().dot((v-pin).normalize())>.9999
                                       and v.distance(pin)>c.dxf.radius*2
                                       and abs(u.distance(pin)-c.dxf.radius)<.1*c.dxf.radius
                                       for other in m.query("LINE") if other.dxf.layer==c.dxf.layer
                                       for u,v in [(other.dxf.start,other.dxf.end),(other.dxf.end,other.dxf.start)]
                                       if v.distance(pin)>0):
                                continue
                            dist = fixed.distance(pivot)
                            if dist > fixed.distance(pin):
                                referenced = any(d.dimtype in (0,1) and min(
                                    fixed.distance(d.dxf.defpoint2)+pivot.distance(d.dxf.defpoint3),
                                    pivot.distance(d.dxf.defpoint2)+fixed.distance(d.dxf.defpoint3))<.02
                                    for d in dims)
                                found.append((referenced,math.degrees(math.asin(fixed.distance(pin)/dist))))
                found = [v for ref,v in found if ref or len(found)==1]
                if len(found)!=1:
                    issues.append("摆动导杆固定铰点未唯一匹配，核实拓扑")
                else:
                    alpha = found[0]
                    if abs(alpha-float(angle[1]))>.05:
                        issues.append(f"导杆半摆角与几何不符，计算 {alpha:.4f}°")
                    stops = re.findall(r"(?:前|后)极位\s*([\d.]+)°",notes)
                    if len(stops)==2:
                        gap = abs(float(stops[0])-float(stops[1]))%360
                        if abs(abs(gap-180)-2*alpha)>.1:
                            issues.append(f"曲柄极位差与几何不符，长行程角 {180+2*alpha:.4f}°")
                    else:
                        issues.append("未识别成对极位角")
            if not any(d.dimtype in (0,1) and abs(d.get_measurement()*scale-float(radius))<.02
                       and min(a.distance(d.dxf.defpoint2)+b.distance(d.dxf.defpoint3),
                               b.distance(d.dxf.defpoint2)+a.distance(d.dxf.defpoint3))<.02 for d in dims):
                issues.append(f"曲柄半径 {radius} 几何匹配，未匹配两铰点间原生尺寸，按图种核实")
    for text in texts:
        speeds = re.findall(r"(\d+(?:\.\d+)?)\s*r/min", text)
        ratios = re.findall(r"(?:带传动|齿轮副)\s*(\d+(?:\.\d+)?)",text)
        if len(speeds)==2 and ratios:
            k=math.prod(map(float,ratios))
            if not k or abs(float(speeds[0])/k-float(speeds[1]))>.01:
                issues.append("传动比与输入、输出转速不一致，核实传动方向及舍入")
    return issues
