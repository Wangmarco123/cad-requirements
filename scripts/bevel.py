"""直交、标准全齿高、无变位直齿锥齿轮测绘联查。"""
import json
import math
import sys


def check(data):
    errors = []

    def require(ok, name):
        if not ok:
            errors.append(name)

    def close(a, b, name):
        require(math.isclose(a, b, rel_tol=0, abs_tol=0.01), name)

    if data["type"] != "straight90_standard":
        raise ValueError("仅限标准无变位直交直齿锥齿轮")
    a, b = data["gears"]
    for g in (a, b):
        if type(g["z"]) is not int or g["z"] <= 0 or not 0 < g["m"] < math.inf:
            raise ValueError("齿数或大端模数无效")
    require(a["m"] == b["m"], "大端模数")
    require(a["pressure"] == b["pressure"] and 0 < a["pressure"] < 90, "压力角")
    close(a["angle"] + b["angle"], 90, "分锥角和")
    close(math.dist(a["apex"], b["apex"]), 0, "共同锥顶")
    close(math.sumprod(a["axis"], b["axis"]) if hasattr(math, "sumprod") else
          sum(x*y for x, y in zip(a["axis"], b["axis"])), 0, "轴交角")
    for g, h in ((a, b), (b, a)):
        axis = g["axis"]
        if not len(axis) == len(g["apex"]) == len(g["back"]) == 3:
            raise ValueError("需三维坐标")
        close(math.hypot(*axis), 1, "单位轴向")
        angle = math.atan2(g["z"], h["z"])
        d = g["m"] * g["z"]
        r = g["m"] * math.hypot(g["z"], h["z"]) / 2
        close(g["angle"], math.degrees(angle), "分锥角")
        close(g["pitch"], d, "大端分度圆")
        close(g["tip"], d + 2*g["m"]*math.cos(angle), "大端齿顶圆")
        close(g["cone"], r, "外锥距")
        require(0 < g["width"] < r, "齿宽")
        end = [p + u*r*math.cos(angle) for p, u in zip(g["apex"], axis)]
        close(math.dist(end, g["back"]), 0, "大端分度圆中心位置")
    for group in ("bearings", "holes", "fits", "chains", "parts", "measures"):
        require(bool(data[group]), "缺项 " + group)
    for row in data["bearings"]:
        d, D, T = row["catalog"]
        require(0 < d < D and T > 0 and bool(row["source"]), "轴承目录")
        for name, expected in zip(("shaft", "seat", "total"), (d, D, T)):
            close(row[name], expected, "轴承 " + name)
        require(row["direction"] in (-1, 1) and row["direction"] == row["design"], "轴承方向")
    for row in data["holes"]:
        x, y = row["base"], row["lid"]
        require(len(x) == len(y) == 2 and math.dist(x, y) <= .01, "结合面孔位")
    for row in data["fits"]:
        close(row["part"], row["assembly"], row["name"])
    for row in data["chains"]:
        close(math.fsum(row["segments"]), row["total"], "尺寸链")
    ids = set()
    for row in data["parts"]:
        k = row["id"]
        require(k and k not in ids and row["count"] > 0 and
                row["count"] == data["instances"].count(k), "明细数量或重复编号")
        ids.add(k)
        if not row["standard"]:
            require(data["sheets"].count(k) == 1, "非标图缺失或重复")
    require(ids == set(data["instances"]) and set(data["sheets"]) <= ids, "清单对应")
    for row in data["measures"]:
        require(row["source"] and row["kind"] in ("实测", "推定", "修正") and
                (row["kind"] != "实测" or (row["raw"] == row["value"] and row["verified"] is True))
                and (row["kind"] == "实测" or row.get("reason")), "尺寸来源或修正说明")
    return errors


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        issues = check(json.load(f))
    print(json.dumps(issues, ensure_ascii=False))
    sys.exit(bool(issues))
