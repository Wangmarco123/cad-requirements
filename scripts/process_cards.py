"""Cross-check machining plans against independently recorded drawing observations."""
import json
import math
import sys
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(row, key, positive=True):
    x = row.get(key)
    require(type(x) in (float, int) and math.isfinite(x)
            and (x > 0 if positive else x >= 0), "无效数值 " + key)
    return x


def names(items):
    require(isinstance(items, list) and all(isinstance(s, str) and s.strip()
            for s in items) and len(items) == len(set(items)), "特征清单缺失或重复")
    return set(items)


def cutting(row, sizes):
    """mm, rpm, m/min, mm/rev. Passes are per surface or per hole."""
    kind = row["类型"]
    require(kind in ("内径", "外径", "平面", "钻孔", "攻丝", "切槽", "其他"), "未知切削类型")
    rpm, diameter, speed, feed, depth = [
        number(row, k) for k in ("转速", "计算直径", "线速度", "每转进给", "切深")]
    count = row["次数"]
    require(type(count) is int and count > 0, "进给次数应为正整数")
    require(abs(math.pi * rpm * diameter / 1000 - speed) <= .050001,
            "线速度与转速、计算直径不符（按一位小数）")
    if kind == "攻丝":
        require(math.isclose(feed, number(row, "导程")), "攻丝每转进给不等于导程")
    if "每齿进给" in row or "齿数" in row:
        require(type(row.get("齿数")) is int and row["齿数"] > 0
                and math.isclose(feed, number(row, "每齿进给") * row["齿数"],
                                 abs_tol=.000001), "铣削每齿与每转进给不符")
    if kind not in ("内径", "外径", "平面"):
        return
    key = row["尺寸链"]
    require(isinstance(key, str) and key.strip(), "缺尺寸链标识")
    before, after = number(row, "切前", False), number(row, "切后", False)
    if key in sizes:
        require(math.isclose(sizes[key], before, abs_tol=1e-6), key + " 前后序尺寸不衔接")
    factor = {"内径": 2, "外径": -2, "平面": 1}[kind]
    change = abs(after - before) if kind == "平面" else after - before
    require(math.isclose(change, factor * depth * count, abs_tol=1e-6),
            key + " 切深、次数或加工方向错误")
    if any(k in row for k in ("单边留量", "目标", "直径留量")):
        stock = number(row, "目标", False) - after
        if kind == "平面":
            require("直径留量" not in row and stock * (after-before) >= 0,
                    "平面余量方向或类型错误")
            stock = abs(stock)
        require(math.isclose(stock / factor, number(row, "单边留量", False), abs_tol=1e-6),
                key + " 单边留量错误")
        if "直径留量" in row:
            require(math.isclose(abs(stock), number(row, "直径留量", False), abs_tol=1e-6),
                    key + " 直径留量错误")
    if "验收区间" in row:
        low, high = row["验收区间"]
        require(low <= after <= high, key + " 切后尺寸超差")
    sizes[key] = after


def check(plan, observations):
    """Use ordered operations, not lexicographic order or page numbers."""
    route = plan["路线"]
    require(isinstance(route, list) and route, "路线为空")
    state, sizes, seen = names(plan["初始"]), {}, set()
    require(isinstance(observations, dict), "缺工序回读")
    for step in route:
        code = step["编号"]
        require(isinstance(code, str) and code.strip() and code not in seen, "工序编号为空或重复")
        seen.add(code)
        try:
            removed, added = names(step.get("移除", [])), names(step["新增"])
            require(removed <= state and not added & state, "特征移除或新增时序错误")
            state = (state - removed) | added
            active = names(step["本序"])
            require(active <= state, "本序加工面不在完成状态")
            obs = observations[code]
            drawn = names(obs["图示"])
            require(drawn == state, f"漏画 {sorted(state-drawn)}，多画或提前出现 {sorted(drawn-state)}")
            require(names(obs["加粗"]) == active, "加粗面与本序不符")
            for k in ("朝向", "定位", "夹紧", "进给"):
                require(isinstance(step[k], str) and step[k].strip() and step[k] == obs[k],
                        k + "未记录或与方案不一致")
            views = names(step["必需视图"])
            require(views and views <= names(obs["视图"]), "缺少必要视图")
            rows = obs["切削"]
            require(isinstance(rows, list) and type(step["切削行数"]) is int
                    and len(rows) == step["切削行数"], "切削行数不符")
            for i, row in enumerate(rows, 1):
                try:
                    cutting(row, sizes)
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f"切削行 {i} {exc}") from exc
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"工序 {code} {exc}") from exc
    require(set(observations) == seen, "回读含路线外工序")
    require(state == names(plan["末态"]), "末态与独立特征清单不符")


if __name__ == "__main__":
    try:
        data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
        check(data["工序计划"], data["工序回读"])
        print("工序记录一致，仍需核对图面、装夹及切削条件")
    except (IndexError, KeyError, TypeError, ValueError, OSError, OverflowError) as exc:
        sys.exit("工序检查失败 " + str(exc))
