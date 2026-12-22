"""Ordinary V-belt design review. SI except diameters and lengths in mm."""
import json
import math
import sys
from decimal import Decimal as D
from fractions import Fraction as Q


def audit(x):
    def number(k, zero=False):
        v = x[k]
        if type(v) not in (float, int) or not math.isfinite(v) or v < 0 or (not zero and not v):
            raise ValueError(k)
        return v

    def count(k):
        if type(x[k]) is not int:
            raise ValueError(k)
        return number(k)

    def exact(k, zero=False):
        return Q(D(str(number(k, zero))))

    if x["type"] != "ordinary_v":
        raise ValueError("仅适用于普通V带")
    if x["basis"] not in ("required", "rated"):
        raise ValueError("basis")
    for k in ("section", "rating_source", "service_source", "basis_source"):
        if not isinstance(x[k], str) or not x[k].strip():
            raise ValueError(k)
    if type(x["verified"]) is not bool:
        raise ValueError("verified")
    z = count("belts")
    cap = count("limit") if "limit" in x else None
    d, big, length, n = map(number, ("small", "large", "length", "rpm"))
    if big < d:
        raise ValueError("small/large")
    gap = big - d
    b = length / 4 - math.pi * (big + d) / 8
    if b <= 0 or b*b < gap*gap/8:
        raise ValueError("带长无可行中心距")
    center = b + math.sqrt(b*b - gap*gap/8)
    if center <= (big+d)/2:
        raise ValueError("带轮相交")
    angle = 180 - math.degrees(2*math.asin(gap/(2*center)))
    v = math.pi*d*n/60000
    ka = exact("wrap_factor")
    if ka > 1:
        raise ValueError("wrap_factor")
    unit = (exact("base_kw") + exact("delta_kw", True))*ka*exact("length_factor")
    rated, required, service = map(exact, ("rated", "required", "service"))
    peak = exact("peak") if "peak" in x else required
    if peak < required:
        raise ValueError("peak")
    load = max(peak, rated if x["basis"] == "rated" else required)*service
    minimum = math.ceil(load/unit)
    errors = []
    if rated < peak:
        errors.append("电机容量不足")
    if z < minimum:
        errors.append("带数不足，禁止向下取整")
    if cap and max(z, minimum) > cap:
        errors.append("超出项目上限，须重选传动参数")
    if v > 30 or angle < 120:
        errors.append("带速或包角越界")
    if count("small_slots") != z or count("large_slots") != z:
        errors.append("槽数与带数不符")
    width = (z-1)*number("pitch")+2*number("edge")
    if not math.isclose(width, number("rim"), abs_tol=1e-6):
        errors.append("轮缘宽度不符")
    if number("hub") < number("key") or x["hub"] > number("seat"):
        errors.append("键、轮毂和轴段长度需复核")
    def force(p):
        tension = 500*float(p)/(v*z)*(2.5/float(ka)-1)+number("mass")*v*v
        return dict(design_kw=float(p), tension_N=tension,
                    shaft_N=2*z*tension*math.sin(math.radians(angle/2)))
    if not x["verified"]:
        errors.append("选值依据未核，限试算")
    return dict(issues=errors, minimum=minimum, unit_kw=float(unit),
                capacity_kw=float(unit*z), rated_covered=unit*z >= rated*service,
                center_mm=center, wrap_deg=angle, speed_ms=v, rim_mm=width,
                operating=force(required*service), governing=force(load))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig") as src:
        result = audit(json.load(src))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    sys.exit(1 if result["issues"] else 0)
