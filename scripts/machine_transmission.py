"""Stepped fixed-axis drives. Speeds in rpm, power in kW."""
from fractions import Fraction
from itertools import product
from math import isfinite, prod, pi


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def num(x, low=0, *, zero=False):
    need(type(x) in (int, float) and isfinite(x) and
         (x >= low if zero else x > low), f"数值越界 {x}")
    return x


def count(x):
    need(type(x) is int and x > 0, "数量须为正整数")
    return x


def series(low, high, n):
    need(count(n) > 1 and num(high) > num(low), "转速端点或级数")
    q = (high / low) ** (1 / (n - 1))
    return [low * q**i for i in range(n)]


def structures(n):
    """Ordered stage counts, excluding one-speed stages."""
    if count(n) == 1:
        yield ()
    for k in range(2, n + 1):
        if n % k == 0:
            for rest in structures(n // k):
                yield (k,) + rest


def pairs(ratio, total, minimum, tolerance):
    count(total)
    count(minimum)
    num(ratio)
    num(tolerance, zero=True)
    return [(a, total-a) for a in range(minimum, total-minimum+1)
            if abs(a/(total-a)/ratio-1) <= tolerance + 1e-12]


def group_candidates(ratios, totals, minimum, tolerance):
    """Candidate common tooth sums with distinct ordered external pairs."""
    need(ratios and len(set(ratios)) == len(ratios), "目标比重复")
    for total in totals:
        options = [pairs(r, total, minimum, tolerance) for r in ratios]
        for choice in product(*options):
            if len(set(choice)) == len(choice):
                yield total, choice


def drive(p):
    # Each selectable route is a chain of groups of external gear pairs.
    out, centers = {}, {}
    tol = num(p["tol"], zero=True)
    need(tol < 1, "转速误差用小数")
    need(p["inputShaft"] and p["outputShaft"], "缺输入输出轴")
    need(type(p["reverseCount"]) is int and p["reverseCount"] >= 0 and
         (("reverse" in p and p["reverseCount"] == p["reverse"]["count"]) or
          ("reverse" not in p and p["reverseCount"] == 0)), "反转支路缺失或级数不符")
    for direction, sign in (("forward", 1), ("reverse", -1)):
        if direction == "reverse" and direction not in p:
            continue
        route = p[direction]
        targets = route["targets"]
        need(len(targets) == count(route["count"]) and
             sorted(set(targets)) == targets, "挡位目标缺失或重复")
        groups = route["groups"]
        need(groups and prod(len(g) for g in groups) == len(targets), "挡位数量不符")
        states = []
        for choice in product(*groups):
            ratio = Fraction(1)
            speeds = [num(p["rpm"]) * num(p["inputRatio"])]
            power = num(p["power"]) * num(p["inputEta"])
            need(p["inputEta"] <= 1, "输入效率")
            loads = []
            shaft = p["inputShaft"]
            visited = {shaft}
            for path in choice:
                need(path, "空路径")
                for pair in path:
                    axes, a, b, module, eta = pair
                    source, end = axes.split(">")
                    need(source == shaft and end and end not in visited, "传动路径断开或回环")
                    shaft = end
                    visited.add(end)
                    axes = ">".join(sorted((source, end)))
                    count(a)
                    count(b)
                    center = (a+b)*num(module)/2
                    need(axes and abs(centers.setdefault(axes, center)-center) < 1e-8,
                         "同轴对中心距不一致")
                    need(num(eta) <= 1, "啮合效率")
                    ratio *= Fraction(-a, b)
                    speeds.append(speeds[-1]*(-a/b))
                    power *= eta
                    loads.append([power, 30000*power/pi/abs(speeds[-1])])
            need(shaft == p["outputShaft"], "输出轴不符")
            need(sign*ratio > 0, "旋向错误")
            states.append((abs(ratio), speeds, loads))
        states.sort()
        need(len({x[0] for x in states}) == len(targets), "重复挡位")
        for i, ((_, speeds, loads), target) in enumerate(zip(states, targets), 1):
            actual = abs(speeds[-1])
            need(abs(actual/num(target)-1) <= tol+1e-12, "转速误差超限")
            key = direction+str(i)
            out[key] = actual
            out[key+".error"] = actual/target-1
            out[key+".path"] = speeds
            out[key+".loads"] = loads
            if "limitNm" in p:
                out[key+".availableNm"] = min(num(p["limitNm"]), loads[-1][1])
    if "demandNm" in p:
        duties = p["demandNm"]
        need(set(duties) == {k[:-6] for k in out if k.endswith(".loads")}, "逐挡需求不完整")
        for key, demand in duties.items():
            available = out.get(key+".availableNm", out[key+".loads"][-1][1])
            need(num(demand, zero=True) <= available, key+" 需求超过可用转矩")
    out["centers"] = centers
    return out
