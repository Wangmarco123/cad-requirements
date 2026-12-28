"""住宅方案检查、图框内排版与节点草图。长度用毫米。"""
import json
import math
import sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import ezdxf
from shapely.geometry import Polygon, box
from stair_check import check


def positive(x):
    if type(x) not in (int, float) or not math.isfinite(x) or x <= 0:
        raise ValueError("须为正数")
    return x


def unique(items):
    items = list(items)
    if not items or any(not str(x).strip() for x in items) or len(set(items)) != len(items):
        raise ValueError("清单为空、编号空白或重复")
    return items


def polygon(points):
    shape = Polygon(points)
    if not shape.is_valid or not shape.area:
        raise ValueError("无效闭合轮廓")
    return shape


def audit(data):
    errors = []
    spec = data["任务"]
    floors = data["楼层"]
    for field in ("层数","单元数","每层井数"):
        if type(spec[field]) is not int or spec[field] < int(field != "每层井数"):
            raise ValueError(field)
    unique(spec["必画"])
    unique(data["雨水管"])
    if set(data["汇水区"]) & set(data["雨水管"]):
        raise ValueError("汇水区与雨水管编号冲突")
    unique(f["层"] for f in floors)
    totals = Counter()
    prior = None
    levels = []
    for f in floors:
        name = f["层"]
        boundary = polygon(f["外框"])
        totals["建筑面积"] += boundary.area / 1e6
        levels.append(f["标高"])
        if prior and prior["标高"] + prior["层高"] != f["标高"]:
            errors.append(name + "标高不连续")
        if prior and sorted(prior["承重轴"]) != sorted(f["承重轴"]):
            errors.append(name + "承重轴变化，复核转换依据")
        if not f["房间"] or not f["承重轴"]:
            errors.append(name + "缺房间或承重轴资料")
        if not f["平面洞口"] and not f["立面洞口"]:
            errors.append(name + "缺洞口资料")
        prior = f
        if positive(f["层高"]) != spec["层高"]:
            errors.append(name + "层高")
        units = unique(f["单元"])
        homes = unique(h[0] for h in f["住户"])
        if len(units) != spec["单元数"] or {h[1] for h in f["住户"]} != set(units):
            errors.append(name + "单元")
        totals["户数"] += len(homes)
        rooms = {}
        for home, unit, kind in f["住户"]:
            required = Counter(spec["户型"][kind])
            actual = Counter(r[1] for r in f["房间"] if r[0] == home)
            if required - actual:
                errors.append(name + home + "缺房间" + str(dict(required-actual)))
        for home, label, rid, pts in f["房间"]:
            if home not in homes or rid in rooms:
                raise ValueError("房间编号或归属错误")
            p = polygon(pts)
            area = p.area / 1e6
            if not boundary.covers(p) or any(p.intersection(q).area > 0 for q in rooms.values()):
                errors.append(name + rid + "越界或重叠")
            rooms[rid] = p
            lo, hi = spec["净面积"][label]
            if not lo <= area <= hi:
                errors.append(name + rid + "净面积")
            totals["使用面积"] += area
        lifts = f["电梯"]
        if len(lifts) != spec["每层井数"] or any(
                not any(polygon(a).equals(polygon(b)) for a in floors[0]["电梯"]) for b in lifts):
            errors.append(name + "电梯数量或井位")
        occupied = list(rooms.values())
        for pts in lifts:
            shaft = polygon(pts)
            if not boundary.covers(shaft) or any(shaft.intersection(q).area for q in occupied):
                errors.append(name + "井道冲突")
            occupied.append(shaft)
        for msg in check(f["层高"], f["级数"], f["步宽"], f["分跑"], f["标高"]):
            errors.append(name + msg)
        for key in ("平面洞口", "立面洞口"):
            if f[key]:
                unique(row[0] for row in f[key])
        if sorted(f["平面洞口"]) != sorted(f["立面洞口"]):
            errors.append(name + "洞口编号、轴距或宽度")
    if len(floors) != spec["层数"]:
        errors.append("层数")
    if levels + [levels[-1]+prior["层高"]] != data["剖面标高"]:
        errors.append("剖面标高")
    totals["使用系数"] = 100 * totals["使用面积"] / totals["建筑面积"]
    totals["户均建筑面积"] = totals["建筑面积"] / totals["户数"]
    for k, value in totals.items():
        expected = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if expected != Decimal(str(data["总说明"][k])):
            errors.append(f"{k}应为{expected}")
    for start in unique(data["汇水区"]):
        seen = set()
        node = start
        while node not in data["雨水管"]:
            if node in seen or node not in data["排水"]:
                errors.append(start + "排水断开或循环")
                break
            seen.add(node)
            nxt = data["排水"][node]
            if data["高程"][node] <= data["高程"][nxt]:
                errors.append(node + "无正坡")
            node = nxt
    return dict(totals), errors


def layout(data, doc):
    # 纸面毫米，按图号分组，先放高度大的视图。空区由项目扣除图签后提供。
    names = unique(v[0] for v in data["视图"])
    if sorted(names) != sorted(unique(data["目录"])) or not set(data["任务"]["必画"]) <= set(names):
        raise ValueError("目录或必画视图不符")
    placed = {}
    for page, zones in data["净区"].items():
        sheet = doc.layouts.new(page)
        used = []
        views = [v for v in data["视图"] if v[1] == page]
        for title, _, w, h, scale, pad in sorted(views, key=lambda v: -v[3]/positive(v[4])):
            width = positive(w)/scale + 2*positive(pad)
            height = positive(h)/scale + 2*pad
            candidates = []
            for x, y, a, b in zones:
                region = box(x, y, x+positive(a), y+positive(b))
                for i in [x]+[p.bounds[2] for p in used]:
                    for j in [y]+[p.bounds[3] for p in used]:
                        r = box(i, j, i+width, j+height)
                        if region.covers(r) and not any(r.intersection(p).area for p in used):
                            candidates.append((j, i))
            if not candidates:
                raise ValueError(page + title + "未找到空位，请调整净区或分图")
            y, x = min(candidates)
            r = box(x, y, x+width, y+height)
            used.append(r)
            sheet.add_lwpolyline(list(r.exterior.coords)[:-1], close=True)
            sheet.add_text(f"{title} 1:{scale}", height=min(3, pad/2),
                           dxfattribs={"style":"CN"}).set_placement((x+1,y+1))
            placed[title] = [page, *r.bounds, scale]
    if set(names) != set(placed):
        raise ValueError("未定义图号")
    return placed


def insert_node(space, name, values, point=(0,0), angle=0):
    """按参数复用图块，保留已有同名块。"""
    import hashlib
    doc = space.doc
    values = tuple(values)
    sig = hashlib.sha256(repr(tuple(map(float,values))).encode()).hexdigest()[:12]
    key = "HOME_"+name+"_"+sig
    def put():
        return space.add_blockref(key,point,dxfattribs={"rotation":angle})
    if key in doc.blocks:
        return put()
    if name not in ("女儿墙","梯步","窗台","地漏","平开门","阳台栏杆"):
        raise ValueError("未知节点"+name)
    w, h, t = map(positive, values)
    if 2*t >= min(w,h):
        raise ValueError("构造厚度超限")
    b = doc.blocks.new(key)
    def rect(x,y,a,c):
        b.add_lwpolyline([(x,y),(x+a,y),(x+a,y+c),(x,y+c)],close=True)
    def line(*pts):
        b.add_lwpolyline(pts)
    if name == "女儿墙":
        rect(0,0,w,t)
        rect(0,t,t,h-t)
        rect(-t/4,h,1.5*t,t/3)
        line((t,h/2),(t,t),(w,t))
    elif name == "梯步":
        for j in range(3):
            line((j*w,j*h),(j*w,(j+1)*h),((j+1)*w,(j+1)*h))
        line((0,-t),(3*w,3*h-t))
    elif name == "窗台":
        rect(0,0,w,h)
        rect(-t,h,w+2*t,t)
        rect(w/2,h+t,t,h/2)
    elif name == "地漏":
        rect(0,0,w,h)
        for r in (t,t/2):
            b.add_circle((w/2,h/2),r)
        for x in (0,w):
            for y in (0,h):
                line((x,y),(w/2,h/2))
    elif name == "平开门":
        rect(0,0,t,h)
        rect(w-t,0,t,h)
        rect(t,h,t,w-2*t)
        b.add_arc((t,h),w-2*t,0,90)
    elif name == "阳台栏杆":
        rect(0,0,w,t)
        rect(0,h,w,t)
        for x in (0,(w-t)/2,w-t):
            rect(x,t,t,h-t)
    else:
        raise ValueError("未知节点"+name)
    return put()


def library(doc, sizes):
    unique(sizes)
    m = doc.modelspace()
    x = -sum(4*w+2*t+1000 for w,h,t in sizes.values())
    for name,values in sizes.items():
        ref = insert_node(m,name,values)
        w,h,t = values
        ref.dxf.insert = (x+t,0)
        m.add_text(name,height=30,dxfattribs={"style":"CN"}).set_placement((x,-t-60))
        x += max(3*w+2*t,300)+150


def plans(doc, data):
    """按输入坐标在模型空间逐层展开，保留原始毫米尺寸。"""
    space = doc.modelspace()
    for name, color in (("HOME-BOUNDARY",7),("HOME-ROOM",3),("HOME-LIFT",1),("HOME-TEXT",7)):
        doc.layers.add(name,color=color)
    offset = 0
    for f in data["楼层"]:
        x0,y0,x1,y1 = polygon(f["外框"]).bounds
        def outline(pts, layer, label):
            space.add_lwpolyline([(x-x0+offset,y-y0) for x,y in pts],close=True,
                                 dxfattribs={"layer":"HOME-"+layer})
            if not label:
                return
            p = polygon(pts).representative_point()
            space.add_text(label,height=150,dxfattribs={"style":"CN","layer":"HOME-TEXT"}).set_placement(
                (p.x-x0+offset,p.y-y0), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
        outline(f["外框"],"BOUNDARY","")
        for home,label,rid,pts in f["房间"]:
            outline(pts,"ROOM",home+" "+label)
        for pts in f["电梯"]:
            outline(pts,"LIFT","电梯")
        space.add_text(f["层"],height=240,dxfattribs={"style":"CN","layer":"HOME-TEXT"}).set_placement((offset,-500))
        offset += x1-x0+2000


def combine(module, count, width):
    """净房间模块沿 X 轴排列，奇数单元镜像。"""
    positive(width)
    if type(count) is not int or count < 1:
        raise ValueError("单元数")
    homes, rooms, lifts = [], [], []
    for i in range(count):
        prefix = str(i+1)+"-"
        def transform(pts):
            if not all(0 <= x <= width for x,y in pts):
                raise ValueError("单元边界")
            return [[i*width+(width-x if i%2 else x), y] for x,y in pts]
        homes.extend([[prefix+h,str(i+1),kind] for h,kind in module["户型"]])
        rooms.extend([[prefix+h,label,prefix+rid,transform(pts)] for h,label,rid,pts in module["房间"]])
        lifts.extend(transform(pts) for pts in module["电梯"])
    return {"单元":[str(i+1) for i in range(count)],"住户":homes,"房间":rooms,"电梯":lifts}




def verify_plan(data, path):
    """图层限定为本工具展开坐标。独立回读，不按实体顺序认领。"""
    doc = ezdxf.readfile(path)
    issues = []
    offset = 0
    expected = {"HOME-ROOM":[], "HOME-LIFT":[], "HOME-BOUNDARY":[]}
    for f in data["楼层"]:
        x,y,right,_ = polygon(f["外框"]).bounds
        for layer, shapes in (("HOME-BOUNDARY",[f["外框"]]),("HOME-ROOM",[r[3] for r in f["房间"]]),
                              ("HOME-LIFT",f["电梯"])):
            for pts in shapes:
                expected[layer].append((f["层"],polygon([(a+offset-x,b-y) for a,b in pts])))
        offset += right-x+2000
    for e in doc.modelspace():
        layer = e.dxf.layer
        if layer not in expected:
            continue
        if e.dxftype() != "LWPOLYLINE" or not e.closed or e.has_arc or e.dxf.elevation or tuple(e.dxf.extrusion)!=(0,0,1):
            issues.append(layer+"非平面直线闭合轮廓")
            continue
        actual = polygon(e.get_points("xy"))
        for i,(_,shape) in enumerate(expected[layer]):
            if actual.equals(shape):
                expected[layer].pop(i)
                break
        else:
            issues.append(layer+"多余或错位 "+e.dxf.handle)
    for layer, rows in expected.items():
        issues.extend(name+layer+"缺失" for name,_ in rows)
    return issues


def build(data, out):
    totals, errors = audit(data)
    doc = ezdxf.new("R2010", units=4)
    doc.styles.new("CN", dxfattribs={"font":"simhei.ttf"})
    placed = layout(data, doc)
    library(doc, data["节点"])
    plans(doc, data)
    out.mkdir(exist_ok=False)
    doc.saveas(out/"住宅草图.dxf")
    if ezdxf.readfile(out/"住宅草图.dxf").audit().has_errors:
        raise ValueError("DXF回读失败")
    errors.extend(verify_plan(data,out/"住宅草图.dxf"))
    (out/"复算.json").write_text(json.dumps({"指标":totals,"排版":placed,"问题":errors,
        "范围":"输入轮廓及清单复算，未验证原图、规范及签审"},ensure_ascii=False,indent=2),"utf8")
    return errors


if __name__ == "__main__":
    result = build(json.loads(Path(sys.argv[1]).read_text("utf-8-sig")), Path(sys.argv[2]))
    sys.exit(1 if result else 0)
