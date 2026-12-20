"""核对等高、末级接平台的楼梯数据，输入均为毫米，非图面标高格式。建筑标高另按米三位核对。"""
import argparse
from fractions import Fraction as F


def check(height, count, width, flights, start=0, digits=0):
    if min(height, count, width) <= 0 or not flights or digits < 0:
        raise ValueError("层高、级数、步宽须为正，至少输入一跑，精度不能为负")
    rise = F(height) / count
    total = 0
    errors = []
    scale = 10 ** digits
    for index, (steps, length, level) in enumerate(flights, 1):
        if steps < 1:
            raise ValueError("每跑级数须为正")
        total += steps
        projection = (steps - 1) * width
        exact = F(start) + total * rise
        rounded = F(int(abs(exact) * scale + F(1, 2)), scale)
        if exact < 0:
            rounded = -rounded
        if length != projection:
            errors.append(f"第{index}跑投影应为 {projection} mm")
        if level != rounded:
            errors.append(f"第{index}跑到达标高应为 {rounded} mm（精确值 {exact} mm）")
    if total != count:
        errors.append(f"分跑合计 {total} 级，与总级数 {count} 不符")
    return errors


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("height", type=F)
    p.add_argument("count", type=int)
    p.add_argument("width", type=F)
    p.add_argument("--flight", nargs=3, action="append", required=True,
                   metavar=("级数", "投影", "到达标高"))
    p.add_argument("--start", type=F, default=0)
    p.add_argument("--digits", type=int, default=0)
    a = p.parse_args()
    try:
        runs = [(int(n), F(x), F(y)) for n, x, y in a.flight]
        issues = check(a.height, a.count, a.width, runs, a.start, a.digits)
    except (ValueError, ZeroDivisionError) as e:
        p.error(str(e))
    print("\n".join(issues) or "输入数据相符，仍须核对图面、净高与依据。")
    raise SystemExit(int(bool(issues)))
