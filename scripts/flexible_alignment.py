"""准静态初筛，单位 N, mm, kg, s, MPa，线速度 mm/s，加速度 m/s²。"""
import math
from production_capacity import number as pos, check


def friction(d):
    load = pos(d["压紧力"])
    drive = pos(d["牵引系数"])*load
    resistance = pos(d["总阻力"], True)+pos(d["质量"])*pos(d["加速度"], True)
    pressure = load/pos(d["面积"])
    check(drive > resistance, "牵引不足")
    check(pos(d["阻滞力"]) > pos(d["层间拖力"], True), "双料风险")
    check(pressure <= pos(d["允许面压"]), "面压超限")
    return dict(牵引裕量=drive-resistance, 平均面压=pressure)


def correction(d):
    left, right = (pos(d[k], True) for k in ("左速", "右速"))
    t = pos(d["时间"])
    angle = math.degrees((right-left)*t/pos(d["接触间距"]))
    distance = (left+right)*t/2
    residual = pos(d["初角"], signed=True)+angle
    check(abs(residual) <= pos(d["角允差"], True), "纠偏方向或角度异常")
    check(distance <= pos(d["可用长度"]), "纠偏距离不足")
    for side in ("横", "纵"):
        check(abs(pos(d[side+"偏差"], signed=True)) <= pos(d[side+"允差"], True), side+"向超差")
    return dict(余角=residual, 行程=distance)


def lift(d):
    eta = pos(d["效率"])
    check(eta <= 1, "效率越界")
    lead = pos(d["导程"])
    torque = pos(d["轴向力"])*lead/(2000*math.pi*eta)
    rpm = 60*pos(d["升速"])/lead
    check(torque <= pos(d["丝杠端可用转矩"]), "丝杠驱动力不足")
    check(rpm <= pos(d["许用转速"]), "丝杠转速超限")
    check(d["轴向力"] <= pos(d["许用轴力"]), "轴向超载")
    return dict(转矩Nm=torque, 转速rpm=rpm)


def stack(d):
    # Top to bottom. Check the mass above each supporting interface.
    m = h = mx = mz = 0
    margin = math.inf
    a = pos(d["加速度"], True)
    for layer in d["自顶向下"]:
        mass, thick = pos(layer["质量"]), pos(layer["厚度"])
        mx += mass*pos(layer["中心"], signed=True)
        mz += m*thick + mass*thick/2
        h += thick
        m += mass
        l, r = [pos(x, signed=True) for x in layer["下接触区"]]
        margin = min(margin, min(mx/m-l, r-mx/m)-mz/m*a/9.81)
        check(pos(layer["静摩擦"])*9.81 > a, "滑移风险")
    check(m > 0 and margin > pos(d["保留边距"], True), "倾覆或支承不足")
    check(m <= pos(d["限重"]) and h <= pos(d["限高"]), "超重或超高")
    return dict(总质量=m, 总高度=h, 最小余边=margin)


def storage(d):
    from decimal import Decimal
    def ratio(a, b):
        return int(Decimal(str(pos(d[a]))) // Decimal(str(pos(d[b]))))
    return dict(容量=min(ratio("限重", "单重"), ratio("限高", "厚度")))


def transfer(d):
    force = pos(d["质量"])*pos(d["加速度"], True)+pos(d["阻力"], True)
    check(pos(d["可用推力"]) > force, "移载推力不足")
    check(pos(d["有效行程"]) >= pos(d["要求行程"]), "移载行程不足")
    return dict(所需推力=force)
