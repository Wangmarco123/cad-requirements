"""Native primitives and readback. No file writes. All model dimensions in mm."""
import math as m
from conveyor import chain, num, need, count


def sprocket(c, profile):
    """Replicate an approved tangent arc sector around the bore, never guess a tooth."""
    ref = chain(c)
    z = ref["齿数"]
    step = 360/z
    arcs = []
    need(len(profile) >= 2, "缺经核准的单齿圆弧")
    for x, y, radius, start, sweep in profile:
        for v in (x, y, start, sweep):
            num(v, signed=True)
        need(0 < abs(sweep) < 360, "圆弧转角")
        arcs.append((complex(x, y), num(radius), start, sweep))
    def unit(angle):
        return complex(m.cos(m.radians(angle)), m.sin(m.radians(angle)))
    def point(a, end):
        o, r, angle, delta = a
        return o+r*unit(angle+end*delta)
    result = []
    for i in range(z):
        for o, r, angle, delta in arcs:
            result.append((o*unit(i*step), r, angle+i*step, delta))
    for a, b in zip(result, result[1:]+result[:1]):
        need(abs(point(a, 1)-point(b, 0)) < 1e-5, "齿廓不闭合")
        ta = unit(a[2]+a[3])*m.copysign(1, a[3])
        tb = unit(b[2])*m.copysign(1, b[3])
        need(abs(ta-tb) < 1e-5, "齿廓不相切")
    radii = []
    for a in arcs:
        o, r, angle, delta = a
        radii.extend([abs(point(a, 0)), abs(point(a, 1))])
        for t in (m.degrees(m.atan2(o.imag, o.real)), m.degrees(m.atan2(o.imag, o.real))+180):
            if ((t-angle)*m.copysign(1, delta)) % 360 <= abs(delta):
                radii.append(abs(o+r*unit(t)))
    need(abs(min(radii)*2-ref["齿根径"]) < .01 and abs(max(radii)*2-ref["齿顶径"]) < .01,
         "齿廓包络不符")
    return [(o.real, o.imag, r, min(angle, angle+delta), max(angle, angle+delta))
            for o, r, angle, delta in result]


def add_profile(space, arcs, layer):
    return [space.add_arc((x, y), r, a, b, dxfattribs={"layer": layer})
            for x, y, r, a, b in arcs]


def check_profile(entities, expected, tol=.001):
    """Order independent; compare centres, radii, sweep and both endpoints."""
    pool = list(entities)
    need(len(pool) == len(expected) > 0, "圆弧数量不符")
    for x, y, radius, a, b in expected:
        for i, e in enumerate(pool):
            if e.dxftype() != "ARC" or tuple(e.dxf.extrusion) != (0, 0, 1):
                continue
            d = e.dxf
            if (m.dist(d.center, (x, y, 0)) <= tol and abs(d.radius-radius) <= tol and
                    abs((d.start_angle-a+180)%360-180) <= 1e-6 and
                    abs((d.end_angle-d.start_angle)%360-(b-a)) <= 1e-6):
                pool.pop(i)
                break
        else:
            raise ValueError("链轮原生圆弧位置、扫角或半径错误")


def roller_section(d, width, wall, shaft, bearing, seat):
    """Concentric straight tube and bearing annuli in axial section. Return closed contours."""
    for value in (d, width, wall, shaft, bearing, seat):
        num(value)
    need(shaft < bearing <= d-2*wall and 2*seat < width, "轴承或筒体干涉")
    def rect(x, y, length, h):
        return [(x,y), (x+length,y), (x+length,y+h), (x,y+h)]
    return {"筒壁": [rect(0,d/2-wall,width,wall), rect(0,-d/2,width,wall)],
            "轴承包络": [rect(x,y,seat,(bearing-shaft)/2)
                        for x in (0,width-seat) for y in (-bearing/2,shaft/2)]}


def layout(views, paper, reserved, gap):
    """Boxes include dimension text and leaders. Pre-scale the envelopes on paper."""
    width, height = paper
    num(width)
    num(height)
    num(gap)
    seen = []
    need(views and not set(views).intersection(reserved), "视图名冲突或空图")
    for name, box in {**reserved, **views}.items():
        x, y, w, h = box
        num(w)
        num(h)
        need(0 <= x <= width-w and 0 <= y <= height-h, name+" 越界")
        for label, (a, b, u, v) in seen:
            if name in reserved and label in reserved:
                continue
            need(x+w+gap <= a or a+u+gap <= x or y+h+gap <= b or b+v+gap <= y,
                 name+" 与 "+label+" 重叠或净距不足")
        seen.append((name, box))
    return seen


def diagrams(report):
    """Return signed XY polylines; repeated abscissas preserve jumps."""
    rows = report["图线节点"]
    return {key: [(r[0], r[i]) for r in rows] for i, key in enumerate(
        ("水平剪力", "垂直剪力", "水平面弯矩", "垂直面弯矩", "合成弯矩节点", "转矩"), 2)}


def roller_centres(pitch, diameter, n):
    need(num(pitch) > num(diameter), "辊距不足")
    return [(i*pitch, 0) for i in range(count(n, 2))]


def check_rollers(entities, expected, diameter, tol=.01):
    positions = []
    for e in entities:
        need(e.dxftype() == "CIRCLE" and abs(e.dxf.radius*2-diameter) <= tol, "辊径或实体类型")
        positions.append(tuple(e.dxf.center))
    need(len(positions) == len(expected) > 0, "滚筒漏画或重复")
    for actual, (x,y) in zip(sorted(positions), sorted(expected)):
        need(m.dist(actual, (x,y,0)) <= tol, "滚筒中心位置偏差")



def chain_pins(c):
    """Nominal pitch polygon for two equal even-tooth sprockets at taut centre distance."""
    ref = chain(c)
    z, p = ref["齿数"], ref["节距"]
    need(z % 2 == 0, "奇数齿另核切点相位")
    n = (ref["链节数"]-z)//2
    radius, a = ref["分度圆"]/2, ref["名义中心距"]
    pins = [(i*p, radius) for i in range(n)]
    for i in range(z//2):
        angle = 2*m.pi*i/z
        pins.append((a+radius*m.sin(angle), radius*m.cos(angle)))
    pins.extend((a-i*p, -radius) for i in range(n))
    for i in range(z//2):
        angle = 2*m.pi*i/z
        pins.append((-radius*m.sin(angle), -radius*m.cos(angle)))
    need(all(m.isclose(m.dist(x,y),p,abs_tol=1e-7) for x,y in zip(pins,pins[1:]+pins[:1])),
         "节距不闭合")
    return pins


def scraper_positions(d):
    from conveyor import scraper
    scraper(d)
    pins = chain_pins(d["链"])
    return pins[::d["附件节数"]]


def add_diagrams(space, report, xscale, rows):
    """rows maps graph name to (baseline, ordinate scale, layer)."""
    num(xscale)
    graphs = diagrams(report)
    need(set(rows) == set(graphs), "图线配置不全")
    result = {}
    for name, points in graphs.items():
        base, scale, layer = rows[name]
        num(base, signed=True)
        num(scale)
        data = []
        for x, y in points:
            xy = (x*xscale, base+y*scale)
            if not data or xy != data[-1]:
                data.append(xy)
        result[name] = space.add_lwpolyline(data, dxfattribs={"layer": layer})
    return result
