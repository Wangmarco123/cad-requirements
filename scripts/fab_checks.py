from panel_cut import need, number, count
from pathlib import Path
from math import dist, isfinite
import json, hashlib, re


def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def pcb(p):
    from fab_geometry import contours, load
    from shapely.geometry import Polygon, Point
    import ezdxf.path

    board = contours(p)
    d = load(p["file"])
    holes = []
    outline = []
    for e in d.modelspace():
        if e.dxftype() == "CIRCLE":
            holes.append([*e.dxf.center.xy][:2] + [2 * e.dxf.radius])
        else:
            need(e.dxftype() == "LWPOLYLINE" and e.closed, "板框须单个闭合多段线")
            outline.append(
                Polygon(
                    [(v.x, v.y) for v in ezdxf.path.make_path(e).flattening(p["sag"])]
                )
            )
    need(
        set(p["layers"].values()) == {"cut"}
        and len(outline) == 1
        and len(holes) > 0
        and board["loops"] == len(holes) + 1,
        "板框及安装孔",
    )
    margin = number(p["edge"], True)
    tol = number(p["tolerance"], True)
    for h in p["mounts"]:
        found = [x for x in holes if dist(x, h) <= tol]
        need(len(found) == 1, "机壳孔位或直径")
        x, y, dia = found[0]
        pt = Point(x, y)
        need(
            outline[0].contains(pt)
            and outline[0].boundary.distance(pt) >= dia / 2 + margin,
            "孔边距",
        )
        holes.remove(found[0])
    need(not holes, "额外孔")
    for role in ("erc", "drc"):
        doc = json.loads(Path(p[role]).read_text("utf-8-sig"))
        need(
            doc.get("source") == p[role + "_source"]
            and doc["source"]
            and doc.get("kicad_version"),
            "报告来源",
        )
        groups = (
            [s["violations"] for s in doc["sheets"]]
            if role == "erc"
            else [
                doc[k] for k in ("violations", "unconnected_items", "schematic_parity")
            ]
        )
        need(
            groups and all(isinstance(g, list) and not g for g in groups),
            "报告未清零或格式不支持",
        )
        board[role] = sha(p[role])
    refs = set()
    for part in p["components"]:
        need(
            part["ref"]
            and part["ref"] not in refs
            and part["footprint"]
            and part["footprint"] == part["bom"]
            and part["side"] in ("F", "B")
            and outline[0].contains(Point(*part["xy"])),
            "封装、位号或布局",
        )
        need(
            not any(dist(part["xy"], x[:2]) <= x[2] / 2 for x in p["mounts"]),
            "元器件中心落入孔内",
        )
        refs.add(part["ref"])
    need(refs and p["gerber"], "缺元件或光绘")
    for name, f in p["gerber"].items():
        v = Path(f).read_bytes().rstrip()
        need(
            b"%FS" in v and b"%MOMM*%" in v and v.endswith(b"M02*"),
            "光绘头尾或单位 " + name,
        )
    board["layers"] = {n: sha(f) for n, f in p["gerber"].items()}
    return board


def space(p):
    for k in ("bottom", "top", "limit", "floor", "clearance"):
        need(isfinite(p[k]), "标高")
    need(
        p["floor"] <= p["bottom"] < p["top"] <= p["limit"]
        and p["bottom"] - p["floor"] >= number(p["clearance"], True),
        "净高或穿层",
    )
    need(
        p["level"] == p["opening_level"] and p["system"] == p["opening_system"],
        "楼层或系统不符",
    )
    for pipe, opening in zip(p["pipe"], p["opening"], strict=True):
        need(
            abs(pipe[0] - opening[0])
            + number(pipe[1]) / 2
            + number(p["allowance"], True)
            <= number(opening[1]) / 2,
            "预留洞偏位",
        )
    need(len(p["pipe"]) == 2, "洞口宽高")
    return dict(headroom=p["bottom"] - p["floor"])


def factory(p):
    need(
        len(p["anchors"]) >= 2 and len(p["anchors"]) == len(p["foundation"]),
        "基础孔数量",
    )
    rest = list(p["foundation"])
    for point in p["anchors"]:
        choices = [x for x in rest if dist(x, point) <= number(p["tolerance"], True)]
        need(len(choices) == 1, "基础孔错位或歧义")
        rest.remove(choices[0])
    need(
        number(p["aisle"]) >= number(p["load"]) + 2 * number(p["side"], True),
        "物流通道宽度",
    )
    need(
        len(set(p["tags"])) == len(p["tags"])
        and p["tags"]
        and set(p["tags"]) == set(p["pid"]),
        "设备编号",
    )
    return dict(spare=p["aisle"] - p["load"])


def trace(p):
    for row in p["values"]:
        need(
            row["source"] in ("客户确认", "原图实测", "模型实测", "计算书")
            and row["location"].strip()
            and row["unit"].strip()
            and isfinite(row["value"])
            and row["value"] == row["drawing"],
            "尺寸依据不充分或不符",
        )
    need(p["values"], "无尺寸")
    return p["values"]


def revision(p):
    need(
        p["old"] != p["new"]
        and p["current"].keys() == p["previous"].keys()
        and p["current"],
        "对象版本集合",
    )
    now = {k: sha(v) for k, v in p["current"].items()}
    need(
        {k for k, h in now.items() if h != p["previous"][k]} == set(p["approved"]),
        "变更范围",
    )
    for k in p["approved"]:
        v = p["previews"][k]
        need(
            v["revision"] == p["new"]
            and v["source"] == now[k]
            and sha(v["file"]) == v["sha256"],
            "预览过期",
        )
    return now


def rebuild(p):
    need(p["old"] != p["new"] and p["parameters"], "未变更或空参数")
    out = {}
    for k, v in p["parameters"].items():
        need(v["unit"] and isfinite(v["target"]) and v["measurements"], "参数")
        for role in p["required"]:
            m = v["measurements"][role]
            need(
                m["revision"] == p["new"]
                and abs(m["actual"] - v["target"]) <= number(v["tol"], True)
                and m["unit"] == v["unit"],
                "重建或单位不同步",
            )
            out[k + "/" + role] = sha(m["file"])
    need(
        {"model", "drawing"} <= set(p["required"]) and p["dof"] == p["errors"] == 0,
        "重建失败或欠约束",
    )
    return out
