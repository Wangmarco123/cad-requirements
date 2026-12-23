"""单流各工位间可流水，时间均为秒，产出单位为件。"""
import math


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(x, zero=False, signed=False):
    check(type(x) in (int, float) and math.isfinite(x) and
          (signed or x > 0 or (zero and x == 0)), f"数值越界 {x}")
    return x


def count(x, zero=False):
    check(type(x) is int, "数量须为整数")
    return number(x, zero)


def label(x):
    check(isinstance(x, str) and x.strip() not in ("", "待核", "待确认", "通过", "无", "-"), "缺依据或定位")
    return x.strip()


def capacity(d):
    rates = {}
    for station in d["工位"]:
        name = label(station["名称"])
        check(name not in rates, "重复工位")
        # Each stage is a list of concurrent durations; stages run in sequence.
        cycle = sum(max(number(t) for t in group) for group in station["阶段"])
        rates[name] = number(cycle) / count(station["每周期件数"])
    slow = max(rates, key=rates.get)
    pitch = rates[slow]
    window = number(d["统计秒"])
    loss = sum(number(d["损失秒"][k], True) for k in ("补料", "输出", "故障", "其他"))
    check(loss < window, "损失时间超界")
    good = number(d["合格率"])
    check(good <= 1, "合格率越界")
    actual = (window-loss) * good / window * 3600 / pitch
    out = dict(瓶颈=slow, 秒每件=rates, 理论件时=3600/pitch, 折算件时=actual)
    if "实测合格件" in d:
        measured = count(d["实测合格件"], True)*3600/window
        check(measured <= (window-loss)*3600/window/pitch + 1e-8, "实测超过同口径产能，核初始在制品")
        out["实测件时"] = measured
    if "目标件时" in d:
        check(min(actual, out.get("实测件时", actual)) >= number(d["目标件时"]), "有效产能不足")
    if {"初存", "缓存事件", "缓存上限"} & set(d):
        n = count(d["初存"], True)
        limit = count(d["缓存上限"])
        check(n <= limit and d["缓存事件"], "缓存初值或事件异常")
        for change in d["缓存事件"]:
            check(type(change) is int and change != 0, "缓存变动量异常")
            n += change
            check(0 <= n <= limit, "缓存溢出或断料")
        out["末存"] = n
    return out
