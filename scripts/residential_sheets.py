"""住宅施工图编排。模型及纸面单位均为毫米。"""
import json
import sys
from pathlib import Path
import ezdxf
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment as Align
from shapely.geometry import box
from housing import insert_node, positive, unique


def text(space, point, label, height, layer="R-TEXT"):
    return space.add_text(str(label), height=height, dxfattribs={
        "style":"R-CN","layer":layer}).set_placement(point,align=Align.MIDDLE_CENTER)


def prepare(doc):
    if doc.units != 4:
        raise ValueError("模型须为毫米")
    if "R-CN" not in doc.styles:
        doc.styles.new("R-CN",dxfattribs={"font":"simhei.ttf"})
    for layer,weight in (("WALL",40),("LINE",20),("TEXT",18),("DIM",15),("VP",13)):
        if "R-"+layer not in doc.layers:
            doc.layers.add("R-"+layer,lineweight=weight,plot=layer!="VP")
    doc.layers.get("R-VP").dxf.plot=0


def sheet(doc, spec, views):
    """根据实测模型窗口和纸面净区自动选择可容纳的最大许可比例。"""
    name = spec["图号"]
    w,h = map(positive,spec["纸张"])
    unique(spec["图名"])
    zones = [box(x,y,x+positive(a),y+positive(b)) for x,y,a,b in spec["净区"]]
    if not all(box(8,28,w-8,h-8).covers(z) for z in zones):
        raise ValueError("净区越过图签或边框")
    cells = []
    for title in spec["图名"]:
        x,y,X,Y = views[title]
        if not len(doc.modelspace()) or X<=x or Y<=y:
            raise ValueError(title+"无模型范围")
        options = []
        for index,z in enumerate(zones):
            a,b,c,d = z.bounds
            if any(z.intersection(t).area for t in cells):
                continue
            for k in spec["比例"][title]:
                if (X-x)/positive(k)<=c-a-8 and (Y-y)/k<=d-b-18:
                    options.append((k,index,z.bounds))
        if not options:
            raise ValueError(title+"放不下，重新分图")
        k,_,bounds = min(options)
        region = box(*bounds)
        cells.append(region)
    lay = doc.layouts.new(name)
    lay.page_setup(size=(w,h),margins=(0,0,0,0),scale=(1,1))
    lay.add_lwpolyline([(6,6),(w-6,6),(w-6,h-6),(6,h-6)],close=True)
    lay.add_line((6,26),(w-6,26))
    text(lay,(w*.28,16),spec["项目"],5)
    text(lay,(w*.68,16),spec["标题"],4)
    text(lay,(w-32,16),name,5)
    log = {}
    for title,z in zip(spec["图名"],cells):
        a,b,c,d = z.bounds
        x,y,X,Y = views[title]
        k = min(k for k in spec["比例"][title] if (X-x)/k<=c-a-8 and (Y-y)/k<=d-b-18)
        width,height = (X-x)/k+4,(Y-y)/k+4
        center = ((x+X)/2,(y+Y)/2)
        if any(box(*v).intersection(box(x-2*k,y-2*k,X+2*k,Y+2*k)).area
               for key,v in views.items() if key!=title):
            raise ValueError(title+"模型窗口串图")
        vp=lay.add_viewport(center=((a+c)/2,(b+d+10)/2),size=(width,height),
                            view_center_point=center,view_height=height*k,
                            dxfattribs={"layer":"R-VP","flags":16384})
        text(lay,((a+c)/2,b+5),f"{title}   1:{k}",3.5)
        log[title]=[vp.dxf.handle,k,*center]
    return log


def measured_box(entities):
    # 不同 CAD 的 TTF 度量存在差异，按实际对齐点为原生文本保留安全宽度。
    extent=bbox.extents(entities)
    for e in entities:
        if e.dxftype()=="TEXT":
            p=e.dxf.align_point if e.dxf.halign or e.dxf.valign else e.dxf.insert
            h=e.dxf.height
            r=h*max(1,len(e.dxf.text))*max(1,e.dxf.width)
            if e.dxf.halign==1 and e.dxf.rotation==0:
                r*=0.85
                v=1.2*h
            else:
                r*=1.65
                v=r
            # 部分转换器将文字起点重置到对齐点，另计整段向右的字宽。
            right=max(r,1.6*h*len(e.dxf.text)*max(1,e.dxf.width))
            extent.extend([(p.x-r,p.y-v,0),(p.x+right,p.y+v,0)])
    return extent


def draw(space, view):
    """在独立模型区生成原生实体，实测包围盒用于排版。"""
    dx,dy=view["原点"]
    def pt(p):
        return (p[0]+dx,p[1]+dy)
    before=len(space)
    items=list(view.get("对象",[]))
    if "复杂构造" in view:
        from residential_complex import objects
        items.extend(objects(view["复杂构造"]))
    for cmd,*args in items:
        if cmd=="线":
            space.add_lwpolyline([pt(p) for p in args],dxfattribs={"layer":"R-LINE"})
        elif cmd in ("墙","框","剖"):
            x,y,w,h=args
            pts=[pt(p) for p in [(x,y),(x+positive(w),y),(x+w,y+positive(h)),(x,y+h)]]
            space.add_lwpolyline(pts,close=True,dxfattribs={"layer":"R-LINE" if cmd=="框" else "R-WALL"})
            if cmd=="剖":
                hatch=space.add_hatch(color=7,dxfattribs={"layer":"R-DIM"})
                hatch.set_pattern_fill("ANSI31",scale=view["比例"]/3,color=7)
                hatch.paths.add_polyline_path(pts,is_closed=True)
        elif cmd=="字":
            p,label,size=args
            text(space,pt(p),label,positive(size)*view["比例"])
        elif cmd=="细部":
            from residential_finish import place
            kind,p,w,h,angle,options=args
            place(space,kind,pt(p),w,h,angle,layer="R-LINE",**options)
        elif cmd=="节点":
            name,values,p,angle=args
            insert_node(space,name,values,pt(p),angle)
        elif cmd=="尺寸":
            p,q,dist=args
            dim=space.add_aligned_dim(p1=pt(p),p2=pt(q),distance=dist,
                override={"dimtxt":2.5,"dimscale":view["比例"],"dimasz":2,"dimdec":0,
                          "dimtad":1,"dimgap":0.7},dxfattribs={"layer":"R-DIM"})
            dim.render()
        elif cmd=="圆":
            space.add_circle(pt(args[0]),positive(args[1]))
        else:
            raise ValueError(cmd)
    extent=measured_box(list(space)[before:])
    if not extent.has_data:
        raise ValueError("缺少几何")
    return [extent.extmin.x,extent.extmin.y,extent.extmax.x,extent.extmax.y]


def measured_views(doc, groups):
    """按真实模型实体句柄分组，避免以文字清单或空窗口通过。"""
    result={}
    seen=set()
    m=doc.modelspace()
    for name,handles in groups.items():
        entities=[]
        for handle in unique(handles):
            e=doc.entitydb.get(handle)
            if not e or not e.is_alive or e.dxf.owner!=m.layout_key or handle in seen:
                raise ValueError(name+"与模型句柄不对应")
            layer=doc.layers.get(e.dxf.layer)
            if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.invisible:
                raise ValueError(name+"有不可打印实体")
            seen.add(handle)
            entities.append(e)
        if not any(e.dxftype() in ("LINE","LWPOLYLINE","POLYLINE","INSERT","CIRCLE","ARC","SPLINE","HATCH")
                   for e in entities):
            raise ValueError(name+"无图形实体")
        ext=measured_box(entities)
        if not ext.has_data:
            raise ValueError(name+"无可量测范围")
        result[name]=[ext.extmin.x,ext.extmin.y,ext.extmax.x,ext.extmax.y]
    return result


def verify_sheets(doc,log):
    for page,items in log.items():
        for title,(handle,k,x,y) in items.items():
            v=doc.entitydb.get(handle)
            if (not v or v.dxftype()!="VIEWPORT" or v not in doc.layouts.get(page)
                or abs(v.dxf.view_height/v.dxf.height-k)>1e-6 or not v.dxf.flags&16384
                or v.dxf.status<=0 or v.dxf.view_twist_angle
                or abs(v.dxf.view_center_point.x-x)>1e-6 or abs(v.dxf.view_center_point.y-y)>1e-6):
                raise ValueError(title+"视口异常")


def bind_existing(src, data, out):
    if out.exists():
        raise FileExistsError(out)
    doc=ezdxf.readfile(src)
    prepare(doc)
    views=measured_views(doc,data["句柄组"])
    titles=unique(t for p in data["图纸"] for t in p["图名"])
    if set(titles)!=set(views):
        raise ValueError("句柄组与图纸目录不符")
    log={p["图号"]:sheet(doc,p,views) for p in data["图纸"]}
    doc.saveas(out)
    result=ezdxf.readfile(out)
    if result.audit().has_errors:
        raise ValueError("回读错误")
    verify_sheets(result,log)
    return log




def compile_set(data, out):
    if "住宅草图" in data:
        from housing import audit
        source=data["住宅草图"]
        _,errors=audit(source)
        if errors:
            raise ValueError(str(errors))
        if len(source["楼层"])!=len(data["各层"]):
            raise ValueError("楼层数量与草图不一致")
        for original,f in zip(source["楼层"],data["各层"]):
            if f["层高"]!=original["层高"]:
                raise ValueError("层高与草图不一致")
            from shapely.geometry import Polygon, Point
            for _,label,rid,pts in original["房间"]:
                if not any(tag==label and Polygon(pts).contains(Point(pos))
                           for pos,tag in f["房间"]):
                    raise ValueError(rid+"草图房间未落实")
    if "各层" in data:
        from residential_views import develop
        develop(data)
    doc=ezdxf.new("R2010",units=4)
    prepare(doc)
    titles=unique(t for page in data["图纸"] for t in page["图名"])
    if set(titles)!=set(data["视图"]):
        raise ValueError("缺视图或有未编排视图")
    views={t:draw(doc.modelspace(),v) for t,v in data["视图"].items()}
    log={}
    for page in data["图纸"]:
        for t in page["图名"]:
            page.setdefault("比例",{})[t]=[data["视图"][t]["比例"]]
        log[page["图号"]]=sheet(doc,page,views)
    doc.layouts.delete("Layout1")
    doc.layouts.set_active_layout(data["图纸"][0]["图号"])
    if out.exists():
        raise FileExistsError(out)
    doc.saveas(out)
    read=ezdxf.readfile(out)
    if read.audit().has_errors:
        raise ValueError("回读错误")
    verify_sheets(read,log)
    return log


if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_text("utf-8-sig"))
    out=Path(sys.argv[2])
    result=bind_existing(Path(sys.argv[3]),data,out) if "句柄组" in data else compile_set(data,out)
    print(json.dumps(result,ensure_ascii=False))
