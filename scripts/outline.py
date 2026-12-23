"""从明确圈定的毫米制 DXF 取轮廓、尺寸和块实例，保留人工选择的基准。"""
import json
import math
import sys
from pathlib import Path

import ezdxf
from ezdxf.path import make_path
from PIL import Image, ImageDraw
from shapely import LineString, polygonize_full, unary_union


def inventory(doc):
    if doc.units != 4:
        raise ValueError("请先核准毫米单位并转换副本")
    result = {"尺寸": [], "图块": []}
    for entity in doc.modelspace().query("DIMENSION INSERT"):
        dxf = entity.dxf
        if entity.dxftype() == "INSERT":
            result["图块"].append([dxf.handle, dxf.name, list(dxf.insert)])
            continue
        label = dxf.get("text", "")
        item = {"句柄": dxf.handle, "文字": label,
                "人工复核": label.strip() not in ("", "<>") or label == " "}
        if entity.dimtype in (0, 1):
            item["几何量距"] = entity.get_measurement()
            item["界线起点"] = [list(dxf.defpoint2), list(dxf.defpoint3)]
            item["比例"] = entity.override().get("dimlfac", 1)
            if item["比例"] != 1:
                item["人工复核"] = True
        else:
            item["人工复核"] = True
        result["尺寸"].append(item)
    return result


def mask(doc, spec):
    width, height = spec["size"]
    step = spec["mm_pixel"]
    x, y = spec["origin"]
    if doc.units != 4 or not math.isfinite(step) or step <= 0 or not (
        0 < width <= 8192 and 0 < height <= 8192):
        raise ValueError("毫米、图幅或分辨率错误")
    image = Image.new("L", (width, height))
    draw = ImageDraw.Draw(image)
    for key, value in (("outer", 255), ("holes", 0)):
        lines = []
        for handle in spec.get(key, []):
            entity = doc.entitydb[handle]
            if entity.dxf.owner != doc.modelspace().layout_key:
                raise ValueError("块内对象须先在副本按变换展开")
            points = list(make_path(entity).flattening(step / 5))
            if any(abs(p.z - points[0].z) > 1e-7 for p in points):
                raise ValueError("只接受平面轮廓")
            lines.append(LineString([(p.x, p.y) for p in points]))
        if not lines and key == "holes":
            continue
        polygons, cuts, loose, invalid = polygonize_full(lines)
        if polygons.is_empty or any(not a.is_empty for a in [cuts, loose, invalid]):
            raise ValueError("缺闭合轮廓或含悬线，请核查所选句柄")
        shape = unary_union(polygons)
        if key == "outer":
            outer = shape
        elif not outer.contains(shape):
            raise ValueError("孔超出外形")
        for poly in polygons.geoms:
            pixels = [((a-x)/step, height-1-(b-y)/step) for a,b in poly.exterior.coords]
            if any(not (1 <= u < width-1 and 1 <= v < height-1) for u,v in pixels):
                raise ValueError("轮廓触边，请扩大共同图幅")
            draw.polygon([(round(u), round(v)) for u,v in pixels], fill=value)
    return image


if __name__ == "__main__":
    doc = ezdxf.readfile(sys.argv[1])
    print(json.dumps(inventory(doc), ensure_ascii=False, allow_nan=False))
    if len(sys.argv) > 2:
        plan = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
        with Path(sys.argv[3]).open("xb") as output:
            mask(doc, plan).save(output, "PNG")
