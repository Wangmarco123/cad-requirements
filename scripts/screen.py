"""First pass without a project ledger. Findings are review candidates, never approval."""
from collections import defaultdict
from pathlib import Path
import re
import sys
import json
import math


def drawing_pdf(path, supplements=(), required=()):
    import pymupdf
    issues = []
    number = r"\d+(?:\.\d+)?"
    companion = set()
    for extra in supplements:
        with pymupdf.open(str(extra)) as other:
            for page in other:
                texts = page.get_text().splitlines()
                if not any(t.strip() for t in texts):
                    issues.append(str(extra)+" 续图未提取到文字")
                companion.update(int(t) for t in texts if re.fullmatch(r"[1-9]\d{0,2}",t.strip()))
    with pymupdf.open(str(path)) as doc:
        for page_no,token in required:
            if not token.strip() or page_no<1 or page_no>len(doc):
                raise ValueError("核实页码和必查内容")
            pattern=r"(?<![\d.])"+r"\s*".join(map(re.escape,"".join(token.split())))+r"(?!\d)"
            if not any(re.search(pattern,line) for line in doc[page_no-1].get_text().splitlines()):
                issues.append(f"第{page_no}页 未找到必查文字 {token}，另核字形、位置及实测")
        for index,page in enumerate(doc,1):
            tag = f"第{index}页 "
            lines = []
            for block in page.get_text("dict",flags=0)["blocks"]:
                for line in block.get("lines",[]):
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    box = pymupdf.Rect(line["bbox"]) * page.rotation_matrix
                    x = box.x0/page.rect.width
                    y = (box.y0+box.y1)/(2*page.rect.height)
                    if .025 < y < .975 and text:
                        lines.append((text,x,y))
            from actual_dims import signals
            issues.extend(tag+h+"，机械件核对实际尺寸，其他图种核对适用性" for h in signals(page.get_text().splitlines()))
            full = "".join(page.get_text().split())
            for phrase in ("待确认", "不得用于加工", "不得用于施工", "禁止用于加工", "禁止用于施工"):
                if phrase in full:
                    issues.append(tag+"图面含审阅限制文字 "+phrase+"，核对用途及独立审阅说明")
            if "\ufffd" in full:
                issues.append(tag+"提取到替换字符，复核字形及复制结果")
            if not lines:
                issues.append(tag+"无法提取文字，需核原图")
                continue
            columns = defaultdict(list)
            for text,x,y in lines:
                if re.fullmatch(r"[1-9]\d{0,2}",text):
                    columns[round(x*100)].append((y,int(text)))
            headers = [x for text,x,y in lines if text.replace(" ","") in ("序号","项号")]
            codes = [x for text,x,y in lines if text.replace(" ","") in ("代号","图号","件号","数量")]
            tables = set()
            ids = set()
            for col,values in columns.items():
                if headers and codes and len(values)>=5:
                    # Only reject a candidate column closer to a non-index header.
                    x = col/100
                    if min(abs(x-v) for v in codes) < min(abs(x-v) for v in headers):
                        continue
                values.sort()
                start=0
                for i in range(1,len(values)+1):
                    if i==len(values) or abs(values[i][1]-values[i-1][1])!=1:
                        if i-start>=5:
                            tables.update((col,y) for y,v in values[start:i])
                            ids.update(v for y,v in values[start:i])
                        start=i
            isolated = {int(text) for text,x,y in lines if (round(x*100),y) not in tables
                        and re.fullmatch(r"[1-9]\d{0,2}",text)}
            missing = sorted(ids-isolated)
            found = sorted(set(missing) & companion)
            if found:
                issues.append(tag+"续图有同号数字，须核对引线指向 "+str(found))
            missing = sorted(set(missing)-companion)
            if missing:
                issues.append(tag+"疑似明细序号缺独立指引，核对续图 "+str(missing))
            if sum('=' in text or '＝' in text for text,x,y in lines)>=4:
                issues.append(tag+'疑似计算页，公式与工程图尺寸须分开复核，以下数值只作线索')
            direct=set()
            for text,x,y in lines:
                match=re.fullmatch(r"(?:\d+\s*[×xX])?\s*[φΦ⌀Ø]?\s*("+number+r")(?:\s*[A-Za-z]+\d+)?",text)
                if match:
                    direct.add(float(match[1]))
            for text,x,y in lines:
                keyword = re.search(r"直径|轴孔|槽宽|槽深|分布圆|中心距|键槽|孔底至槽底",text)
                if not keyword:
                    continue
                if len(text)>130:
                    continue
                text = re.sub(r"(?:见图?\s*\d+(?:-\d+)?|\d+\s*[:：]\s*\d+)", "", text[keyword.start():])
                for n in re.findall(r"(?<![a-zA-Z\d.])"+number,text):
                    if float(n)>0 and float(n) not in direct:
                        issues.append(tag+"说明或表格数值未匹配独立尺寸 "+n+" ｜"+text[:72])
    return sorted(set(issues))


def linear_check(dim):
    """Only simple numeric overrides in model space; paper-space units can differ."""
    if dim.dxf.paperspace or dim.dimtype not in (0, 1):
        return []
    label = (dim.dxf.text or "").strip()
    match = re.fullmatch(r"(?:%%[cC]|[φΦ⌀Ø])?\s*(\d+(?:\.\d+)?)", label)
    if not match:
        return []
    style = dim.override()
    factor = style.get("dimlfac", 1.0)
    if factor <= 0 or style.get("dimlunit", 2) != 2 or style.get("dimrnd", 0):
        return []
    measured = abs(dim.get_measurement()) * factor
    number = match[1]
    half = .5 * 10**-len(number.partition(".")[2])
    if abs(float(number) - measured) > half + 1e-8:
        return [f"{dim.dxf.handle} 手填线性尺寸 {label} 与定义点投影乘倍率 {measured:.10g} 不符，核对视图和单位"]
    return []


def _circle3(a, b, c):
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-9:
        return None
    s = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
    x = (s[0] * (b[1] - c[1]) + s[1] * (c[1] - a[1]) + s[2] * (a[1] - b[1])) / d
    y = (s[0] * (c[0] - b[0]) + s[1] * (a[0] - c[0]) + s[2] * (b[0] - a[0])) / d
    return x, y, math.hypot(a[0] - x, a[1] - y)


def faceted_arcs(space, min_segments=6, max_step=31.0):
    """Straight-segment polylines that trace a circle or arc. Such curves have no centre or radius,
    so DIMRADIUS/DIMDIAMETER and centre snaps fail. Bulged segments are true arcs and are skipped."""
    found = []
    for e in space.query("LWPOLYLINE POLYLINE"):
        if e.dxftype() == "LWPOLYLINE":
            raw = list(e.get_points("xyb"))
            if any(abs(b) > 1e-9 for _, _, b in raw):
                continue
            pts = [(x, y) for x, y, _ in raw]
            closed = e.closed
        else:
            if not e.is_2d_polyline:
                continue
            vs = list(e.vertices)
            if any(abs(v.dxf.bulge) > 1e-9 for v in vs):
                continue
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in vs]
            closed = e.is_closed
        if closed and pts and math.dist(pts[0], pts[-1]) > 1e-9:
            pts.append(pts[0])
        i = 0
        while i + 3 < len(pts):
            c = _circle3(pts[i], pts[i + 1], pts[i + 2])
            seg = math.dist(pts[i], pts[i + 1])
            if not c or c[2] < 1e-6 or seg <= 0 or math.degrees(seg / c[2]) > max_step:
                i += 1
                continue
            tol = max(1e-4, c[2] * 1e-3)
            j = i + 2
            while j + 1 < len(pts):
                q = pts[j + 1]
                if abs(math.dist(q, c[:2]) - c[2]) > tol or abs(math.dist(pts[j], q) - seg) > 0.02 * seg:
                    break
                j += 1
                if j - i >= 6:
                    c = _circle3(pts[i], pts[(i + j) // 2], pts[j]) or c
            if j - i >= min_segments:
                found.append((e.dxf.handle, round(c[2], 3), j - i, e.dxf.layer))
                i = j
            else:
                i += 1
    return found


def open_hatch_edges(space, tol=0.05, min_gap=1.0):
    """Section-hatch boundaries that no visible line follows. A local section whose window clipped away
    real edges (flange top, end face, washer bottom) leaves hatching that floats and bolts that stop short."""
    from shapely.geometry import LineString
    from shapely.strtree import STRtree
    from ezdxf import path as ezpath
    curves = []
    for e in space.query("LINE LWPOLYLINE POLYLINE ARC CIRCLE ELLIPSE SPLINE"):
        try:
            pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(tol / 2)]
        except Exception:
            continue
        if len(pts) >= 2:
            curves.append(LineString(pts))
    if not curves:
        return []
    tree = STRtree(curves)
    found = []
    for h in space.query("HATCH"):
        if h.dxf.solid_fill:
            continue
        gap = 0.0
        for bp in h.paths:
            try:
                pts = [(v.x, v.y) for v in ezpath.from_hatch_boundary_path(bp).flattening(tol / 2)]
            except Exception:
                continue
            for a, b in zip(pts, pts[1:]):
                seg = LineString([a, b])
                n = max(1, int(seg.length / 0.5))
                for k in range(n):
                    p = seg.interpolate((k + 0.5) / n, normalized=True)
                    if not any(curves[i].distance(p) <= tol for i in tree.query(p.buffer(tol))):
                        gap += seg.length / n
        if gap >= min_gap:
            found.append((h.dxf.handle, round(gap, 1), h.dxf.layer))
    return found


def lines_in_hatch(doc, space, inset=0.2, dot=2.5):
    """Thick visible outlines running inside a section-hatch region: another part overlaps the sectioned
    part (interference, or a local section drawn over a bolt/plug)."""
    from shapely.geometry import LineString, Polygon
    from shapely.strtree import STRtree
    from ezdxf import path as ezpath
    def thick(e):
        lw = e.dxf.lineweight
        if lw is None or lw < 0:
            lay = doc.layers.get(e.dxf.layer) if e.dxf.layer in doc.layers else None
            lw = lay.dxf.lineweight if lay is not None else -3
        return lw >= 35 or re.search(r"OUTLINE|粗实线|轮廓", e.dxf.layer, re.I)
    regions = []
    for h in space.query("HATCH"):
        if h.dxf.solid_fill:
            continue
        area = None
        for bp in h.paths:   # 奇偶规则：内环（孔）从外环中扣除
            try:
                pts = [(v.x, v.y) for v in ezpath.from_hatch_boundary_path(bp).flattening(0.02)]
                poly = Polygon(pts).buffer(0)
            except Exception:
                continue
            area = poly if area is None else area.symmetric_difference(poly)
        if area is not None:
            area = area.buffer(-inset)
            if not area.is_empty:
                regions.append((area, h.dxf.handle))
    if not regions:
        return []
    tree = STRtree([r for r, _ in regions])
    found = {}
    for e in space.query("LINE LWPOLYLINE POLYLINE ARC CIRCLE"):
        if not thick(e):
            continue
        try:
            ln = LineString([(v.x, v.y) for v in ezpath.make_path(e).flattening(0.02)])
        except Exception:
            continue
        x0, y0, x1, y1 = ln.bounds
        if ln.is_closed and max(x1 - x0, y1 - y0) <= dot:   # 引线端点圆点等小记号
            continue
        for i in tree.query(ln):
            part = ln.intersection(regions[i][0])
            if part.length > 1.0:
                found[(regions[i][1], e.dxf.handle)] = round(part.length, 1)
    return [(h, eh, L) for (h, eh), L in found.items()]


def drawing_dxf(path):
    import ezdxf
    doc=ezdxf.readfile(path)
    from features import drawing
    issues=drawing(doc.modelspace())
    from actual_dims import layout_signals
    for space in doc.layouts:
        issues.extend(space.name+" "+h+"，机械件核对实际尺寸，其他图种核对适用性" for h in layout_signals(space))
    # 轮廓化文字（免字库字形）的笔画允许是折线，按图层名排除
    textlike=re.compile(r"TEXT|GLYPH|FONT|文字|字形|字体",re.I)
    faceted=[f for layout in doc.layouts for f in faceted_arcs(layout) if not textlike.search(f[3])]
    if faceted:
        sample="、".join(f"{h}/{lay} R≈{r:g}" for h,r,_,lay in faceted[:5])
        issues.append(f"{len(faceted)} 处圆或圆弧由直线段多段线拼成（如 {sample}），无圆心半径，半径、直径标注和圆心捕捉无法拾取，应输出 CIRCLE/ARC 或带凸度多段线")
    loose=[f for layout in doc.layouts for f in open_hatch_edges(layout)]
    if loose:
        sample="、".join(f"{h} 缺 {g:g}" for h,g,_ in loose[:5])
        issues.append(f"{len(loose)} 处剖面线区域边界没有轮廓线或波浪线（如 {sample}，单位同图形），局部剖窗口可能裁掉了真实轮廓，螺栓、孔壁与凸缘之间会断开")
    inside=[f for layout in doc.layouts for f in lines_in_hatch(doc,layout)]
    if inside:
        sample="、".join(f"剖面 {h} 内有粗实线 {eh}（长 {L:g}）" for h,eh,L in inside[:5])
        issues.append(f"{len(inside)} 处粗实线穿入剖面线区域（{sample}），可能是零件干涉或局部剖与螺栓、螺塞重叠，核对设计尺寸")
    dims=[e for layout in doc.layouts for e in layout.query("DIMENSION")]
    if not dims:
        issues.append("模型与布局无直接原生标注，复查块内对象及图种")
    if not doc.query("TEXT MTEXT ATTRIB"):
        issues.append("无常规可编辑文字对象，复查轮廓化和表格")
    for dim in dims:
        h=dim.dxf.handle
        label=dim.dxf.text
        if label and label.count("<>")!=1:
            issues.append(h+" 尺寸文字被替换或隐藏")
        if dim.dimtype in (0,1):
            issues.extend(linear_check(dim))
        if dim.dxf.layer not in doc.layers:
            issues.append(h+" 标注图层未定义")
            continue
        layer=doc.layers.get(dim.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or dim.dxf.invisible:
            issues.append(h+" 标注可能不可见或不打印")
        if dim.dimtype not in (0,1,3,4):
            continue
        factor=dim.override().get("dimlfac",1.0)
        if not math.isclose(factor,1):
            issues.append(f"{h} 尺寸倍率 {factor:g}，需对照视图及模型单位")
        if not dim.get_geometry_block():
            issues.append(h+" 标注显示块缺失或为空")
    return issues


def screen(path):
    ext=Path(path).suffix.lower()
    if ext in (".stp",".step"):
        from geometry import solid_scan
        return solid_scan(path)
    if ext==".pdf":
        return drawing_pdf(path)
    if ext==".dxf":
        return drawing_dxf(path)
    raise ValueError("不支持该格式，请先导出可搜索工程图 PDF 或回读 DXF")


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("files",nargs="+")
    parser.add_argument("--supplement",action="append",default=[])
    parser.add_argument('--require-text',action='append',nargs=2,metavar=('PAGE','TOKEN'),default=[])
    args=parser.parse_args()
    if args.require_text and (len(args.files)!=1 or Path(args.files[0]).suffix.lower()!='.pdf'):
        parser.error('必查文字只用于单份 PDF')
    if args.supplement and (len(args.files)!=1 or Path(args.files[0]).suffix.lower()!=".pdf"):
        parser.error("续图只能指定给单份主图 PDF")
    result={}
    for name in args.files:
        try:
            result[name]=drawing_pdf(name,args.supplement,[(int(i),t) for i,t in args.require_text]) if args.supplement or args.require_text else screen(name)
        except Exception as exc:
            result[name]=["无法检查 "+str(exc)]
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(int(any(result.values())))
