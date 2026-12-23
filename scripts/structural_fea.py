"""Review recorded linear static results, not a solver."""
from production_capacity import label, number, count, check


def static(d):
    for k in ("工况", "材料依据", "载荷来源", "约束", "接触", "奇异点处理", "取值位置", "求解记录"):
        label(d[k])
    check(label(d["模型版"]) == label(d["求解版"]), "求解版次不一致")
    check(number(d["计算载荷N"]) == number(d["施加载荷N"]), "载荷不一致")
    grids = d["网格"]
    check(len(grids) >= 2, "缺加密对比")
    prev = 0
    for row in grids:
        n, s, u = row
        check(count(n) > prev, "单元数未递增")
        prev = n
        number(s)
        number(u, True)
    tol = number(d["收敛限"], True)
    check(tol < 1, "收敛限用小数")
    ds, du = [abs(a-b)/max(abs(b), 1e-15) for a, b in zip(grids[-2][1:], grids[-1][1:])]
    check(max(ds, du) <= tol, "网格敏感")
    check(s <= number(d["许用MPa"]) and u <= number(d["位移限mm"]), "强度或刚度超限")
    ref = number(d["手算MPa"])
    diff = abs(s-ref)/ref
    check(diff <= number(d["对比限"], True), "手算偏差超限")
    return dict(应力变化=ds, 位移变化=du, 手算偏差=diff, 强度裕量比=d["许用MPa"]/s)
