"""等节距单排啮合模块网带，单位 mm、r/min、m/s。"""
from math import isfinite, sin, pi


def check(pitch, teeth, rpm, speed, pitch_diameter, limits, positions,
          fixed, travel, growth, radius=None, minimum=None):
    def number(x):
        return type(x) in (int, float) and isfinite(x)

    if (type(teeth) is not int or teeth < 3 or
            not all(number(x) and x > 0 for x in
                    (pitch, rpm, speed, pitch_diameter)) or
            not all(number(x) and x >= 0 for x in (*limits, growth, *travel))):
        raise ValueError("参数或单位")
    d = pitch / sin(pi / teeth)
    v = pitch * teeth * rpm / 60000
    dt, vt = limits
    if abs(d - pitch_diameter) > dt or abs(v - speed) > vt:
        raise ValueError("分度圆或平均线速度")
    if (not positions or not all(number(x) for x in positions)
            or any(b <= a for a, b in zip(positions, positions[1:]))
            or type(fixed) is not int or not 0 <= fixed < len(positions)
            or len(travel) != len(positions) or travel[fixed] != 0):
        raise ValueError("单轮定位及轴向排列")
    for x, gap in zip(positions, travel):
        if gap < abs(x - positions[fixed]) * growth:
            raise ValueError("横向浮动量不足")
    if (radius, minimum) != (None, None):
        if not all(number(r) and r > 0 for r in (radius, minimum)) or radius < minimum:
            raise ValueError("同基准转弯半径")
    return d, v
