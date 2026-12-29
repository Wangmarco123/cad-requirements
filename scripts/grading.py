"""园林竖向复算。输入长度和标高均为米，坡度用百分数。"""
import math


def check(frame, paper, metres_per_unit, scale, rows):
    def positive(x):
        if not math.isfinite(x) or x <= 0:
            raise ValueError("缺失或无效长度、单位或比例")
        return x
    if len(frame) != 2 or len(paper) != 2 or not rows:
        raise ValueError("缺图幅或计算段")
    for side, mm in zip(frame, paper):
        ratio = positive(side)*positive(metres_per_unit)*1000/positive(mm)
        if not math.isclose(ratio, positive(scale), rel_tol=0.001):
            raise ValueError("图幅与标称比例冲突")
    nodes = {}
    for start, end, high, low, kind, span, rate in rows:
        if not start or not end or start == end:
            raise ValueError("节点编号错误")
        for key, z in ((start, high), (end, low)):
            if not math.isfinite(z) or abs(nodes.setdefault(key, z)-z) > 0.0005:
                raise ValueError("节点标高不一致")
        delta = positive(span)*positive(rate)
        if kind == "坡":
            delta /= 100
        elif kind != "阶" or not float(span).is_integer():
            raise ValueError("不支持的类型或非整级台阶")
        if high <= low or abs(high-low-delta) > 0.0005:
            raise ValueError("方向或高差不符")
    return nodes


def park(longitudinal, cross, *, frozen=False, permeable=False,
         main=False, steps=False, approach=False):
    """园路坡度绝对值，百分数。返回违反项与偏离建议项。"""
    for val in (longitudinal, cross):
        if not math.isfinite(val) or val < 0:
            raise ValueError("坡度须为非负有限数")
    errors, notes = [], []
    if main and steps:
        errors.append("主路设阶")
    if frozen and longitudinal > 6:
        errors.append("冰雪地区纵坡超过6%")
    if approach and longitudinal > 2:
        errors.append("较陡路接广场缓坡段超过2%")
    if cross > 4:
        errors.append("横坡超过4%")
    if not (cross or longitudinal):
        errors.append("纵横同零")
    if not 1 <= cross <= (1.5 if frozen or permeable else 2):
        notes.append("偏离横坡推荐范围")
    return errors, notes
