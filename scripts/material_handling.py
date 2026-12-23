"""Case router shared by planning, dispatch and release."""
from production_capacity import capacity, label, check, number
from flexible_alignment import storage, friction, correction, stack, lift, transfer
from structural_fea import static
from reference_audit import audit


def alignment(d):
    for name, values in d["规格"].items():
        label(name)
        lo, typical, hi, low_limit, high_limit = map(lambda v: number(v, True), values)
        check(low_limit <= lo <= typical <= hi <= high_limit, "调节范围不覆盖 "+name)
    check(d["规格"], "缺规格")
    return dict(已核维度=sorted(d["规格"]))


METHODS = {"规格": alignment, "储料": storage, "分离": friction, "产能": capacity,
           "纠偏": correction, "升降": lift, "堆叠": stack, "移载": transfer,
           "静力": static, "文献": audit}


def calculate(cases):
    out = {}
    for name, item in cases.items():
        label(name)
        label(item["依据"])
        method = item["类型"]
        check(method in METHODS, "未知工况 "+method)
        out[name] = METHODS[method](item)
        if method == "储料":
            check(out[name]["容量"] >= 1, "无法容纳一件")
    return out
