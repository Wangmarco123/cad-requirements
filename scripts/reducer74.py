"""Local outlined PDF readings and single-path, parallel-axis reducer screening."""
import json
from math import cos, radians
from pathlib import Path
from hashlib import sha256
from itertools import combinations
import pymupdf
from reducer95 import angle, need, value, clean


def recognize(pdf, areas, engine=None):
    import numpy as np
    import cv2
    if engine is None:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    output = []
    with pymupdf.open(pdf) as doc:
        for page, name, box, rotation in areas:
            need(1 <= page <= len(doc) and rotation in (0,90,180,270), "页码或旋转角")
            p = doc[page-1]
            x,y,u,v = box
            need(0 <= x < u <= 1 and 0 <= y < v <= 1, "归一化读数区域")
            clip = pymupdf.Rect(x,y,u,v)*pymupdf.Matrix(p.rect.width,p.rect.height)
            z = min(8.,2800/max(clip.width,clip.height))
            pix = p.get_pixmap(matrix=pymupdf.Matrix(z,z),clip=clip,alpha=False)
            a = np.rot90(np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3),rotation//90)
            a = cv2.copyMakeBorder(a,16,16,16,16,cv2.BORDER_CONSTANT,value=(255,255,255))
            lines,_ = engine(a,use_cls=False)
            output.append(dict(页=page,字段=name,区域=box,逆时针=rotation,
                               候选=[[s,round(float(c),4)] for _,s,c in (lines or [])],须复读=True))
    return output


def interval(t):
    n,l,h = map(value,t)
    need(n > 0 and h >= l and n+l > 0,"基本尺寸或偏差")
    return n+l,n+h


def audit(s):
    shafts, gears = s["轴"], s["轮"]
    errors, gaps = [], {}
    def check(ok, why):
        if not ok:
            errors.append(why)
    need(len(shafts)>=2 and len(s["级"])==len(shafts)-1,"串联轴数")
    for k,q in shafts.items():
        left,right = q["支承"]
        check([left["形式"],right["形式"]].count("固定")==1 and
              {left["形式"],right["形式"]}=={"固定","游动"},k+" 固游配置")
        for j,r in enumerate((left,right)):
            key = k+str(j+1)
            d,D,B = map(value,r["轴承"])
            need(0<d<D and B>0,"轴承")
            check(d==r["轴颈"] and D==r["座孔"],key+" 轴承内外径")
            check(all(clean(x) for x in r["内圈"]) and len(r["内圈"])==2,key+" 内圈挡面")
            fixed = r["形式"]=="固定"
            check(len(r["外圈"])==2 and all(clean(x) for x in r["外圈"]),key+" 外圈边界")
            space = value(r["腔宽"])-B
            check(abs(space)<1e-6 if fixed else space>=value(q["热伸长"])>0,key+" 轴向余量")
        check(left["位置"]<right["位置"],k+" 支承顺序")
        check(abs(sum(map(value,q["段长"]))-value(q["总长"]))<1e-5 and min(q["段长"])>0,k+" 轴段不闭合")
    seen, path = set(), []
    for x,y in s["级"]:
        a,b=gears[x],gears[y]
        i,j=a["轴"],b["轴"]
        need(i!=j and x not in seen and y not in seen and (not path or path[-1]==i),"传动次序")
        seen.update((x,y))
        if not path:
            path.append(i)
        path.append(j)
        for g in (a,b):
            need(g["标准无变位"] is True and type(g["齿数"]) is int and g["齿数"]>0 and
                 value(g["模数"])>0 and 0<value(g["压力角"])<90,"非标准齿部需专项")
            beta=angle(g["角"])
            d=g["模数"]*g["齿数"]/cos(radians(beta))
            check(abs(d+2*g["模数"]-value(g["外径"]))<=.0051,x+"/"+y+" 齿顶圆")
            l,r=g["区间"]
            L,R=shafts[g["轴"]]["支承"]
            check(L["位置"]+L["轴承"][2]/2<l<r<R["位置"]-R["轴承"][2]/2,g["轴"]+" 齿面侵入支承")
        check(all(a[f]==b[f] for f in ("模数","压力角","角")),x+y+" 齿制")
        check((a["旋向"],b["旋向"]) in ((("左","右"),("右","左")) if angle(a["角"]) else (("直","直"),)),x+y+" 旋向")
        pitch = a["模数"]*(a["齿数"]+b["齿数"])/(2*cos(radians(angle(a["角"]))))
        check(abs(abs(shafts[i]["横坐标"]-shafts[j]["横坐标"])-pitch)<=.0051,x+y+" 轴距")
        u,v=a["区间"]
        U,V=b["区间"]
        check(min(v,V)-max(u,U)>=min(v-u,V-U)-1e-6,x+y+" 窄轮齿宽未覆盖")
    need(set(path)==set(shafts) and seen==set(gears),"悬空传动")
    for x,y in combinations(gears,2):
        if any({x,y}==set(p) for p in s["级"]):
            continue
        a,b=gears[x],gears[y]
        u,v=a["区间"]
        U,V=b["区间"]
        if max(u,U)<min(v,V):
            check(abs(shafts[a["轴"]]["横坐标"]-shafts[b["轴"]]["横坐标"])>(a["外径"]+b["外径"])/2,x+y+" 非配对轮重叠")
    for x,g in gears.items():
        for k,q in shafts.items():
            if k!=g["轴"]:
                check(abs(q["横坐标"]-shafts[g["轴"]]["横坐标"])>(q["轴身包络"]+g["外径"])/2,x+k+" 齿顶碰轴身")
        check(value(g["外径"])/2+value(s["底隙"])<=value(s["内底深"]),x+" 箱底余量")
    need(s["配合"],"缺配合")
    for k,h,b,H,B,lo,hi in s["配合"]:
        need(clean(k) and k not in gaps and value(lo)<=value(hi),"配合编号或限值")
        check(h==H and b==B and h[0]==b[0],k+" 装配与零件公差不符")
        l,r=interval(h)
        u,v=interval(b)
        gaps[k]=[round(l-v,6),round(r-u,6)]
        check(lo<=gaps[k][0]<=gaps[k][1]<=hi,k+" 极限间隙超界")
    return dict(问题=errors,极限间隙=gaps,范围="名义结构及已录入偏差，另核实体、轴承寿命和实际热位移")


def spans(doc, rows):
    need(doc.units == 4 and rows, "需毫米原尺寸模型和测量项")
    model = doc.modelspace()
    def point(ref):
        handle, i = ref
        e = doc.entitydb[handle]
        need(e.dxf.owner == model.layout_key and type(i) is int and i >= 0, "非模型对象或顶点无效")
        need(e.dxftype() in ("LINE","LWPOLYLINE"), "需直线或轻量多段线")
        if e.dxftype() == "LINE":
            pts = [e.dxf.start, e.dxf.end]
        else:
            pts = list(e.vertices_in_wcs())
        return pts[i]
    result = {}
    for name, axis, start, end, nominal, tol in rows:
        need(axis in ("x","y") and clean(name) and name not in result, "投影名或方向错误")
        need(0 <= value(tol) < value(nominal), "跨度或读数差")
        delta = point(start)-point(end)
        need(abs(delta.z)<1e-6, "顶点不在同一标高")
        actual = abs(value(getattr(delta,axis)))
        result[name] = dict(实测=actual,名义=nominal,符合=abs(actual-nominal)<=tol+1e-8)
    return result


def run(file):
    data=json.loads(Path(file).read_text("utf-8-sig"))
    pdf=Path(file).parent/data["图纸"]
    need(sha256(pdf.read_bytes()).hexdigest()==data["摘要"],"错版")
    result=audit(data) if "轴" in data else {"问题":["仅识读，未核结构"]}
    if "回读" in data:
        import ezdxf
        check = data["回读"]
        path = Path(file).parent/check["文件"]
        need(sha256(path.read_bytes()).hexdigest()==check["摘要"], "DXF 与选点记录错版")
        doc = ezdxf.readfile(path)
        measured = spans(doc,check["跨度"]) if "跨度" in check else {}
        need(measured or check.get("油标尺") or check.get("轴系剖面"), "缺回读检测项")
        if "轴系剖面" in check:
            from gear_section import section
            report = section(doc,check["轴系剖面"])
            result["轴系剖面"] = report
            result["问题"].extend(report["问题"])
        if "油标尺" in check:
            from oil_gauge import gauge
            result["油标尺"] = gauge(doc,check["油标尺"])
            result["问题"].extend(result["油标尺"]["问题"])
        result["几何复测"] = measured
        result["问题"].extend(k+" 跨度不符" for k,v in measured.items() if not v["符合"])
    if data.get("区域"):
        result["轮廓识读"]=recognize(pdf,data["区域"])
        result["问题"].append("逐格复读后另行录入结构参数")
    return result
