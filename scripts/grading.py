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
