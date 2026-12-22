"""装饰施工放线。毫米模型、项目局部坐标。回读几何与独立设计值逐项比对。"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import ezdxf

CODES = ("基准", "主控", "完成面", "标高", "点位", "投影", "排版", "净距", "隐蔽")
WORDS = ("装饰放线", "装饰施工放线", "装修放线", "全投影放样", "装修一米线",
         "墙体定位放线", "完成面放线", "机电末端强制定位", "装饰工程测量放线",
         "装饰工程放线", "样板间放线", "精装修全投影", "装修施工放线", "装饰测量放线")


def required(req):
    name = req.get("要求", "")
    return ("放线计划" in req or req.get("专项") == "装饰放线"
            or any(w in name for w in WORDS)
            or (req.get("专业") in ("02", "建筑", "建筑装修", "建筑与室内装修")
                and ("放线" in name or "十字控制轴线" in name)))


def need(ok, why):
    if not ok:
        raise ValueError(why)


def num(x):
    need(type(x) in (float, int) and math.isfinite(x), "须有限实数")
    return x


def note(s):
    need(isinstance(s, str) and s.strip() and s.strip() not in ("未核", "待确认", "通过"), "缺依据或实查记录")
    return s


def audit(plan, path):
    raw = Path(path).read_bytes()
    doc = ezdxf.readfile(path)
    need(doc.units == 4 and plan["单位"] == "mm", "仅支持毫米模型")
    need(plan["模式"] in ("设计", "现场"), "缺设计或现场分类")
    if plan["模式"] == "现场":
        for key in ("移交", "仪检", "实测", "验线"):
            note(plan[key])
    tol = num(plan["容差"])
    need(tol >= 0, "负容差")
    note(plan["精度依据"])
    model = doc.modelspace()
    result, issues, frames, points, used = [], [], {}, {}, set()
    active = set()

    def entity(h):
        e = doc.entitydb.get(h)
        need(e is not None and e.is_alive and e.dxf.owner == model.layout_key, "非模型实体 "+str(h))
        return e

    def line(h):
        e = entity(h)
        need(e.dxftype() == "LINE", "控制或边界须为直线 "+h)
        a, b = e.dxf.start, e.dxf.end
        need(a.z == b.z and a.distance(b) > 0, "斜出平面或零长 "+h)
        return a.vec2, b.vec2

    def check(code, key, value, target, limit=tol):
        active.add(code)
        delta = num(num(value) - num(target))
        result.append([code, key, value, target, delta, limit, source])
        if abs(delta) > limit + 1e-9:
            issues.append(key)

    for name, f in plan["图区"].items():
        note(name)
        source = note(f["来源"])
        a, b = line(f["X"])
        c, d = line(f["Y"])
        u, v = (b-a).normalize(), (d-c).normalize()
        need(u.det(v) > 0, "轴平行或非右手系")
        o = a + u * ((c-a).det(v)/u.det(v))
        for tag, start, end, vec in (("X", a, b, u), ("Y", c, d, v)):
            lo, hi = f[tag+"范围"]
            need(num(lo) <= 0 <= num(hi) and lo < hi, "范围须包含原点")
            check("基准", name+tag+"贯通", max(0, (start-o).dot(vec)-lo, hi-(end-o).dot(vec)), 0)
        angle = num(f["角秒容差"])
        need(0 <= angle < 90*3600, "角度限值错误")
        check("基准", name+"正交秒", math.degrees(math.asin(max(-1,min(1,u.dot(v)))))*3600, 0, angle)
        frames[name] = (o, u, u.orthogonal())
    need(frames, "无控制网")

    def local(p, name):
        o, u, v = frames[name]
        return ((p-o).dot(u), (p-o).dot(v))

    def edge(h, name, i):
        a, b = line(h)
        return local(a, name)[i], local(b, name)[i]

    handles = set()
    for r in plan["实物"]:
        key, kind, name, h = note(r["编号"]), r["类别"], r["图区"], r["句柄"]
        source = note(r["来源"])
        need(key not in used, "重复编号 "+key)
        used.add(key)
        need(h not in handles, "重复实物句柄 "+h)
        handles.add(h)
        e = entity(h)
        need(e.dxf.layer == note(r["图层"]), key+" 图层不符")
        if kind == "点位":
            typ = e.dxftype()
            need(typ in ("POINT", "INSERT", "CIRCLE"), "不支持的点位类型")
            if typ != "POINT":
                need(e.dxf.extrusion == (0,0,1), "点位法向不支持")
            if typ == "INSERT":
                need(e.dxf.row_count == e.dxf.column_count == 1 and not e.block().block.is_xref, "阵列或外参需展开")
            p = {"POINT":"location","INSERT":"insert","CIRCLE":"center"}[typ]
            xy = local(getattr(e.dxf, p).vec2, name)
            for i, axis in enumerate("XY"):
                check(kind, key+axis, xy[i], r[axis])
            points[key] = xy
            if "Z" in r:
                check(kind, key+"Z", getattr(e.dxf,p).z, r["Z"])
            else:
                note(r["安装高度依据"])
            continue
        need(kind in ("主控","完成面","标高","排版","隐蔽"), "不支持的线类")
        need(r["量向"] in ("X","Y"), "缺量向")
        i = int(r["量向"] == "Y")
        ends = edge(h, name, i)
        target = num(r["定位"])
        if kind == "完成面":
            base = edge(r["基层"], name, i)
            base_span = sorted(edge(r["基层"],name,1-i))
            face_span = sorted(edge(h,name,1-i))
            check(kind,key+"基层覆盖",max(0,base_span[0]-face_span[0],face_span[1]-base_span[1]),0)
            layers = r["分层"]
            need(layers and all(num(t)>0 for t in layers) and num(r["方向"]) in (-1,1), "构造或方向有误")
            for n in range(2):
                check(kind, key+"厚度"+str(n), ends[n]-base[n], sum(layers)*r["方向"])
        if kind == "标高":
            need(i == 1, "立面标高量向应为Y")
            check(kind, key+"一米", target, num(r["地坪"])+1000+num(r["距一米线"]))
        if kind == "排版":
            tile, joint = num(r["板宽"]), num(r["缝宽"])
            need(tile>0 and joint>=0 and type(r["格序"]) is int, "排版参数异常")
            check(kind, key+"分格", target, num(r["起铺"])+r["格序"]*(tile+joint))
        if kind == "隐蔽":
            note(r["管线依据"])
        for n, val in enumerate(ends):
            check(kind, key+"端"+str(n), val, target)
        if kind == "主控" or "覆盖" in r:
            lo, hi = r["覆盖"]
            need(num(lo)<num(hi), "覆盖范围异常")
            start, end = sorted(edge(h, name, 1-i))
            check(kind, key+"覆盖", max(0,start-lo,hi-end), 0)
    for layer in plan.get("全查图层", []):
        on_layer = {e.dxf.handle for e in model if e.dxf.layer == note(layer)}
        need(on_layer and on_layer <= handles, "放线图层为空或漏查 "+layer)
    need(used, "无实物检查")
    for pair in plan["关联"]:
        a, b = pair["甲"], pair["乙"]
        source = note(pair["来源"])
        need(a != b, "禁止自比")
        x, y = (q-p for p,q in zip(points[a],points[b]))
        label = a+"→"+b
        if pair["类别"] == "投影":
            check("投影", label+"X", x, pair["偏X"])
            check("投影", label+"Y", y, pair["偏Y"])
        else:
            need(pair["类别"]=="净距" and num(pair["最小中心距"])>=0, "缺净距依据")
            check("净距", label, min(0,math.hypot(x,y)-pair["最小中心距"]), 0, 0)
    need(set(plan["不适用"]) == set(CODES)-active, "未覆盖项与不适用清单不符")
    for reason in plan["不适用"].values():
        note(reason)
    return {"回读摘要":hashlib.sha256(raw).hexdigest(),"实测":result,"偏差":issues}


def verify(plan, review, digest, obj, file):
    need(review["对象"] == obj and review["交付摘要"] == digest, "放线对象或摘要不一致")
    path = Path(review["回读"])
    need(path.is_absolute(), "放线回读须绝对路径")
    if file.suffix.lower() == ".dxf":
        need(path.resolve() == file.resolve(), "须回读实际交付 DXF")
    else:
        note(review["转换记录"])
    data = audit(plan, path)
    need(data == review["报告"] and not data["偏差"], "放线偏差或报告过期")
    for k in ("源图逐项", "轴网传递", "标注与打印", "跨图核对", "未覆盖处置"):
        note(review[k])


def safe(row):
    return ["'"+x if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")) else x for x in row]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxf", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--points", type=Path, help="按点导出放线数据提取表")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text("utf-8-sig"))
    data = audit(plan, args.dxf)
    if args.points:
        values = {v[1]:v[2] for v in data["实测"] if v[0]=="点位"}
        with args.points.open("x",encoding="utf-8-sig",newline="") as out:
            writer=csv.writer(out)
            writer.writerow(["编号","户型","楼层","房间","图区","对象","轴X句柄","轴Y句柄",
                             "设计X","设计Y","回读X","回读Y","设计Z或高度依据","回读Z","来源","模式"])
            for r in plan["实物"]:
                if r["类别"] != "点位":
                    continue
                k=r["编号"]
                f=plan["图区"][r["图区"]]
                row=[k,f.get("户型",""),f.get("楼层",""),r.get("房间",""),r["图区"],
                     r.get("名称",k),f["X"],f["Y"],r["X"],r["Y"],values[k+"X"],values[k+"Y"],
                     r.get("Z",r.get("安装高度依据")),values.get(k+"Z",""),r["来源"],plan["模式"]]
                writer.writerow(safe(row))
    if args.csv:
        with args.csv.open("x", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["类别","检查项","回读值","设计值","偏差","限值","来源"])
            for row in data["实测"]:
                writer.writerow(safe(row))
    print(json.dumps(data,ensure_ascii=False,indent=2))
    raise SystemExit(int(bool(data["偏差"])))
