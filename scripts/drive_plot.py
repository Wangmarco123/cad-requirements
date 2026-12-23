"""Editable engineering graphs for a constant torque / constant power motor."""
import json
import math
import sys
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from variable_drive import reach, same, need


def geometry(p):
    out = reach(p)
    start, _, end = p["spindle"]
    lo = min(start, *(out["low_"+k] for k in p["gears"]))
    hi = max(end, *(out["high_"+k] for k in p["gears"]))
    peak = max(out["torque_"+k] for k in p["gears"])
    power = p["continuousKW"][0]
    for i, key in enumerate(p.get("order", p["gears"])):
        gear = p["gears"][key]
        a, b, c = [out[f+"_"+key] for f in ("low", "base", "high")]
        def x(n):
            return 35+215*math.log(n/lo)/math.log(hi/lo)
        def linear(n):
            return 35+215*n/hi
        torque = out["torque_"+key]
        y = i*160
        yield key, y, (a, b, c), {
            "SPEED": [(x(a), y+123), (x(b), y+123), (x(c), y+123)],
            "POWER": [(linear(n), y+66+34*gear["eta"]*min(1, n/b)) for n in (a,b,c)],
            "TORQUE": [(linear(n), y+10+34*torque/peak*min(1, b/n))
                       for n in [a]+[b*(c/b)**(j/48) for j in range(49)]]
        }, (hi, power, peak)


def draw(p, path):
    doc = ezdxf.new("R2010")
    doc.units = 4
    for name, weight in (("SPEED", 50), ("POWER", 50), ("TORQUE", 50), ("GRID", 18)):
        doc.layers.add(name, lineweight=weight)
    m = doc.modelspace()
    def text(s, x, y):
        m.add_text(s, height=2.6).set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)
    def line(x, y, u, v):
        m.add_line((x, y), (u, v), dxfattribs={"layer":"GRID"})
    for key, y, values, curves, (hi, power, peak) in geometry(p):
        for layer, points in curves.items():
            m.add_lwpolyline(points, dxfattribs={"layer":layer})
        text(key+"   n (log, r/min)", 135, y+148)
        for j, ((x, h), n) in enumerate(zip(curves["SPEED"], values)):
            line(x, h-2, x, h+2)
            tx = 55+85*j
            line(x, h+2, tx, h+11)
            text(("min", "base", "max")[j]+f" {n:.6g}", tx, h+15)
        for offset, unit, maximum in [(66, "kW", power), (10, "N m", peak)]:
            h = y+offset
            line(35, h, 255, h)
            line(35, h, 35, h+36)
            text("0", 35, h-4)
            text(f"{maximum:.5g} "+unit, 16, h+34)
            text(f"{hi:.6g} r/min", 250, h-4)
            text("n", 140, h-4)
    with Path(path).open("xt", encoding="utf8") as stream:
        doc.write(stream)
    verify(p, path)


def verify(p, path):
    doc = ezdxf.readfile(path)
    need(doc.units == 4 and not doc.audit().errors, "图元或单位异常")
    texts = [t.dxf.text for t in doc.modelspace().query("TEXT")]
    labels = []
    for key, _, values, _, (hi,power,peak) in geometry(p):
        labels.append(key+"   n (log, r/min)")
        labels.extend(s+f" {v:.6g}" for s,v in zip(("min","base","max"),values))
        for maximum, unit in [(power,"kW"),(peak,"N m")]:
            labels.extend(["0",f"{maximum:.5g} "+unit,f"{hi:.6g} r/min","n"])
    need(sorted(texts) == sorted(labels), "坐标或挡位标签错误")
    rows = list(doc.modelspace().query("LWPOLYLINE"))
    expected = [(k, v) for _, _, _, curves, _ in geometry(p) for k, v in curves.items()]
    need(len(rows) == len(expected), "曲线数量不符")
    for row, (layer, points) in zip(rows, expected):
        need(row.dxf.layer == layer and not row.closed and len(row) == len(points), "曲线类型不符")
        for (x,y,_,_,bulge), (a,b) in zip(row, points):
            x, y, bulge = map(float, (x,y,bulge))
            same(bulge, 0, "曲线含弧")
            same(x, a, "转速坐标不符")
            same(y, b, "特性曲线纵坐标不符")


if __name__ == "__main__":
    source, case, output = sys.argv[1:]
    job = json.loads(Path(source).read_text(encoding="utf-8-sig"))
    draw(job["机床计划"]["cases"]["V"][case], output)
