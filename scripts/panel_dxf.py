"""按板号有序生成局部加工核对图。不输出机床代码。"""

from panel_cut import need
from fab_checks import sha
from collections import Counter
import ezdxf


def layer(h):
    return (
        "DRILL_" + h["face"] + "_" + h["type"] + "_" + str(h["depth"]).replace(".", "p")
    )


def verify_panel(path, part, holes):
    d = ezdxf.readfile(path)
    m = d.modelspace()
    a = list(m.query("LWPOLYLINE"))
    circles = list(m.query("CIRCLE"))
    need(
        d.units == 4
        and len(a) == 1
        and a[0].closed
        and a[0].dxf.layer == "PROFILE"
        and len(m) == 1 + len(circles),
        "实体、单位或图层",
    )
    w, h, t = part["blank"]
    need(
        list(a[0].get_points())
        == [(x, y, 0, 0, 0) for x, y in [(0, 0), (w, 0), (w, h), (0, h)]]
        and a[0].dxf.elevation == 0
        and a[0].dxf.extrusion == (0, 0, 1),
        "净料尺寸或坐标系",
    )
    need(
        all(e.dxf.extrusion == (0, 0, 1) and e.dxf.center.z == 0 for e in circles),
        "非正向孔",
    )
    actual = Counter(
        (e.dxf.layer, e.dxf.center.x, e.dxf.center.y, 2 * e.dxf.radius) for e in circles
    )
    need(
        actual == Counter((layer(x), x["x"], x["y"], x["diameter"]) for x in holes),
        "孔位、面别、直径或孔深不符",
    )
    return sha(path)


def write_panels(root, r):
    result = {}
    for i, part in enumerate(r["parts"], 1):
        path = root / f"panel-{i:04}.dxf"
        holes = [x for x in r["holes"] if x["id"] == part["id"]]
        d = ezdxf.new("R2010", units=4)
        d.layers.add("PROFILE")
        m = d.modelspace()
        w, h, _ = part["blank"]
        m.add_lwpolyline(
            [(0, 0), (w, 0), (w, h), (0, h)],
            close=True,
            dxfattribs={"layer": "PROFILE"},
        )
        for x in holes:
            name = layer(x)
            if name not in d.layers:
                d.layers.add(name)
            m.add_circle(
                (x["x"], x["y"]), x["diameter"] / 2, dxfattribs={"layer": name}
            )
        with path.open("x", encoding="ascii") as f:
            d.write(f)
        result[part["id"]] = dict(
            file=path.name, sha256=verify_panel(path, part, holes)
        )
    return result
