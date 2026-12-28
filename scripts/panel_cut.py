"""矩形板，mm。局部 u 向右、v 向上，四边按左、右、下、上。"""

from math import isfinite, dist
from collections import Counter


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def number(x, zero=False):
    need(
        type(x) in (int, float) and isfinite(x) and (x > 0 or zero and x == 0),
        "尺寸须为有限正数或允许的零值",
    )
    return x


def count(x):
    need(type(x) == int and x > 0, "件数或孔数")
    return x


def cut(p):
    parts = []
    holes = []
    hardware = Counter()
    for item in p["panels"]:
        u, v, t = map(number, item["finished"])
        l, r, b, a = [number(x, True) for x in item["bands"]]
        w, h = number(u - l - r), number(v - b - a)
        need(
            item["grain"] in ["u", "v", "none"]
            and item["material"].strip()
            and item["id"].strip(),
            "纹向材料编号",
        )
        for i in range(count(item["qty"])):
            key = item["id"] + "-" + str(i + 1)
            need(not any(x["id"] == key for x in parts), "重号")
            parts.append(
                dict(
                    id=key,
                    blank=[w, h, t],
                    finished=[u, v, t],
                    bands=[l, r, b, a],
                    grain=item["grain"],
                    material=item["material"],
                )
            )
            local = []
            for row in item["drills"]:
                d = number(row["diameter"])
                depth = number(row["depth"])
                margin = number(row["edge"], True)
                need(
                    row["face"] in ("A", "B")
                    and row["origin"] in ("LB", "RB", "LT", "RT")
                    and row["source"].strip(),
                    "面别、基准或五金依据",
                )
                need(
                    (
                        depth == t
                        if row["type"] == "through"
                        else row["type"] == "blind" and depth < t
                    ),
                    "孔深或类型",
                )
                n = count(row["count"])
                pitch = number(row["pitch"], n == 1)
                need(row["axis"] in ["u", "v"], "排孔方向")
                for j in range(n):
                    x = number(row["u"]) + (pitch * j if row["axis"] == "u" else 0)
                    y = number(row["v"]) + (pitch * j if row["axis"] == "v" else 0)
                    x = (u - x if "R" in row["origin"] else x) - l
                    y = (v - y if "T" in row["origin"] else y) - b
                    need(
                        min(x, y, w - x, h - y) >= d / 2 + margin,
                        "越界或边距不足 " + key,
                    )
                    for other in local:
                        if row["face"] == other["face"] or depth + other["depth"] >= t:
                            need(
                                dist((x, y), (other["x"], other["y"]))
                                > (d + other["diameter"]) / 2,
                                "孔重叠 " + key,
                            )
                    local.append(
                        dict(
                            id=key,
                            face=row["face"],
                            x=x,
                            y=y,
                            diameter=d,
                            depth=depth,
                            type=row["type"],
                        )
                    )
            holes.extend(local)
            for k, q in item["hardware"].items():
                hardware[k] += count(q)
    need(parts, "空拆单")
    # 固定板向，按材质与厚度分仓，行架排料
    sw, sh = map(number, p["usable"])
    kerf = number(p["kerf"], True)
    bins = {}
    for part in sorted(parts, key=lambda x: -x["blank"][1]):
        w, h, t = part["blank"]
        need(w <= sw and h <= sh, "超板幅")
        sheets = bins.setdefault((part["material"], t, part["grain"]), [])
        slot = next((s for s in sheets if s[1] + w <= sw and h <= s[3]), None)
        if not slot:
            y = sheets[-1][2] + sheets[-1][3] + kerf if sheets else 0
            num = sheets[-1][0] if sheets else 1
            if y + h > sh:
                num += 1
                y = 0
            slot = [num, 0, y, h]
            sheets.append(slot)
        part.update(sheet=slot[0], left=slot[1], bottom=slot[2])
        slot[1] += w + kerf
    return dict(parts=parts, holes=holes, hardware=dict(hardware))


def cabinet(p):
    # 两侧通高，上下板夹装，背板外贴，门板外盖，深度为箱体净外深
    w, h, d, t, back = map(number, p["body"])
    n = count(p["doors"])
    gap = number(p["gap"], True)
    dims = {
        "side": (d, h, t, 2),
        "deck": (w - 2 * t, d, t, 2),
        "back": (w, h, back, 1),
        "door": ((w - (n + 1) * gap) / n, h - 2 * gap, number(p["door_t"]), n),
    }
    return cut(
        dict(
            p,
            panels=[
                dict(p["spec"][k], id=k, finished=list(v[:3]), qty=v[3])
                for k, v in dims.items()
            ],
        )
    )
