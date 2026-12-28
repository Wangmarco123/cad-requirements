"""离线图册深检。输出仅为候选和待核证据。"""
from collections import Counter
import json,math,sys
from pathlib import Path
from shapely.geometry import Polygon
from shapely.ops import unary_union
from ezdxf.path import from_hatch
import ezdxf,pymupdf
from assembly_graph import graph,categories
from reducer_views import norm,digest,profile


def axes(lines,angle=None):
    if len(lines)>2800:raise ValueError('先指定单视图边界')
    weights=Counter()
    for a,b,c,d in lines:
        length=math.hypot(a-c,b-d)
        if length>2:weights[round(math.degrees(math.atan2(d-b,c-a))%180,3)%180]+=length
    angles=[angle] if angle is not None else [k for k,_ in weights.most_common(8)]
    out=[]
    for direction in angles:
        if not math.isfinite(direction):raise ValueError('方向')
        t=math.radians(direction)
        def rotate(x,y):return (round(x*math.cos(t)+y*math.sin(t),4),round(y*math.cos(t)-x*math.sin(t),4))
        raw=[(*rotate(a,b),*rotate(c,d)) for a,b,c,d in lines]
        steps=profile(raw)
        if steps:
            out.append(dict(angle=direction,steps=steps,length=round(steps[-1][1]-steps[0][0],3)))
    return sorted(out,key=lambda p:len(p['steps']),reverse=True)


def section(hatches,checks):
    shapes=[];issues=[];records=[]
    for e in hatches:
        try:
            rings=[]
            region=Polygon()
            for boundary in from_hatch(e):
                if not boundary.is_closed:raise ValueError('开口')
                p=Polygon([(v.x,v.y) for v in boundary.flattening(.02)])
                if not p.is_valid or p.area<=0:raise ValueError('无效边界')
                rings.append(p)
            if any(x.overlaps(y) or x.equals(y) for i,x in enumerate(rings) for y in rings[:i]):raise ValueError('交叠边界')
            for i,p in enumerate(rings):
                depth=sum(q.contains(p) for j,q in enumerate(rings) if i!=j)
                if e.dxf.hatch_style==0 or depth<=2-e.dxf.hatch_style:
                    region=region.symmetric_difference(p)
            if region.is_empty or not region.is_valid:raise ValueError('空剖面')
        except Exception:
            issues.append('边界需另核 '+str(e.dxf.handle))
            continue
        shapes.append(region)
        records.append(dict(handle=e.dxf.handle,pattern=e.dxf.pattern_name,rotation=e.dxf.pattern_angle,
                            area=region.area,bounds=list(region.bounds)))
    merged=unary_union(shapes)
    overlap=sum(p.area for p in shapes)-merged.area
    if overlap>.01:issues.append('填充重叠候选')
    from shapely.strtree import STRtree
    tree=STRtree(shapes)
    contacts=[]
    for i,poly in enumerate(shapes):
        for j in tree.query(poly):
            if j>=i:continue
            seg=poly.boundary.intersection(shapes[j].boundary).length
            if seg>.05:
                contacts.append(dict(pair=[records[i]['handle'],records[j]['handle']],length=seg,
                    same_pattern=all(records[i][k]==records[j][k] for k in ('pattern','rotation'))))
    results=[]
    for r in checks:
        p=Polygon(r['outer'],r.get('holes',[]))
        if not p.is_valid or p.area<=0 or r['type'] not in ('material','void') or not r['source'].strip() or not 0<=r['tol']<1:
            raise ValueError('复核区无效')
        ratio=p.intersection(merged).area/p.area
        error=1-ratio if r['type']=='material' else ratio
        if error>r['tol']+1e-9:issues.append(r['id']+' 漏填或误填')
        results.append(dict(id=r['id'],coverage=ratio,error=error))
    if not checks:issues.append('未绑定对照剖切区域')
    return dict(regions=records,shared_edges=contacts,union_area=merged.area,overlap=overlap,checks=results,issues=issues)


def analyze(p):
    f=Path(p['path']);page=p.get('page',1)
    original=digest(f)
    result=dict(sha256=original,page=page,issues=[],scope='识别候选，未经原图复核和专业签审')
    issues=result['issues']
    if original!=p.get('sha256',original):raise ValueError('输入已变化')
    instances=[];tokens=[];lines=[];leaders=[];hatches=[]
    if f.suffix.lower()=='.dxf':
        doc=ezdxf.readfile(f)
        if doc.units!=4 or page!=1:raise ValueError('只接受毫米模型空间')
        def visit(seq,depth):
            if depth>12:raise ValueError('块嵌套')
            for e in seq:
                k=e.dxftype();a=e.dxf
                if k=='INSERT':
                    attrs={a.dxf.tag.upper():norm(a.dxf.text) for a in e.attribs}
                    tag=attrs.get('ITEM') or attrs.get('序号')
                    if tag:
                        instances.append(dict(id=tag,name=attrs.get('PART_NAME') or attrs.get('名称'),block=a.name,
                            handle=a.handle,parent=attrs.get('PARENT_ITEM'),mate=attrs.get('MATE_ITEM'),
                            point=[a.insert.x,a.insert.y]))
                    visit(e.attribs,depth+1)
                    visit(e.virtual_entities(skipped_entity_callback=lambda *args:issues.append('块未完全展开')),depth+1)
                elif k in ('TEXT','MTEXT','ATTRIB'):tokens.append((a.insert.x,a.insert.y,norm(e.plain_text())))
                elif k=='HATCH':hatches.append(e)
                elif k=='LWPOLYLINE':visit(e.virtual_entities(),depth+1)
                elif k=='LINE':
                    line=(a.start.x,a.start.y,a.end.x,a.end.y)
                    leaders.append(line)
                    if not p.get('layer') or p['layer']==a.layer:lines.append(line)
                elif k=='WIPEOUT':issues.append('遮罩需原生目视核查')
        visit(doc.modelspace(),0)
        if hatches or p.get('sections'):
            result['section']=section(hatches,p.get('sections',[]))
            issues.extend(result['section']['issues'])
    elif f.suffix.lower()=='.pdf' and not p.get('scan'):
        if type(page)!=int or page<1:raise ValueError('页码')
        with pymupdf.open(f) as pdf:
            pg=pdf[page-1]
            scale=p.get('scale',1)
            if not 0<scale<math.inf:raise ValueError('比例')
            k=25.4/72*scale
            for a,b,c,d,s,*_ in pg.get_text('words'):
                tokens.append(((a+c)*k/2,-(b+d)*k/2,norm(s)))
            for shape in pg.get_drawings():
                for row in shape['items']:
                    if row[0]=='l':
                        a,b=row[1:]
                        line=(a.x*k,-a.y*k,b.x*k,-b.y*k)
                        leaders.append(line)
                        if (shape['width'] or 0)>=1:lines.append(line)
            if not p.get('scale'):lines=[];issues.append('缺视图比例')
    if f.suffix.lower()!='.dxf' and (p.get('scan') or not tokens or p.get('scan_also')):
        from scan_reducer import scan
        s=scan(f,page,p.get('dpi',160))
        result['scan']=s
        issues.extend(s['warnings'])
        if not tokens:
            tokens=[(t['center'][0],-t['center'][1],t['text']) for t in s['tokens'] if t['confidence']>=.8]
    if 'sections' in p and 'section' not in result:issues.append('像素或矢量线条不能验证填充实体')
    if p.get('templates'):
        from scan_reducer import locate
        result['matches']=locate(f,page,p.get('dpi',160),p['templates'])
        for item in result['matches']:
            if len(item['boxes'])!=item['expected']:issues.append(item['name']+' 模板命中数量异常')
    words='|'.join(s for _,_,s in tokens)
    if p.get('axis') and '齿数' in words and '模数' in words and not all(slot.get('box') for slot in p['axis']):
        issues.append('齿轮或装配视图应单独框选轴系')
    elif p.get('axis'):
        for slot in p['axis']:
            seq=lines
            if 'box' in slot:
                l,b,r,t=slot['box']
                seq=[s for s in lines if all(l<=x<=r and b<=y<=t for x,y in (s[:2],s[2:]))]
            hits=axes(seq,slot.get('angle'))
            if hits and 'expected' not in slot:issues.append('轴段候选尚未绑定独立尺寸')
            result.setdefault('axes',[]).append(hits)
            if hits and 'expected' in slot:
                ref=slot['expected']
                tol=slot['tolerance']
                if not math.isfinite(tol) or tol<0 or not ref or not all(math.isfinite(x) and x>0 for pair in ref for x in pair):raise ValueError('轴段对照参数')
                pair=[(r-l,d) for l,r,d in hits[0]['steps']]
                def same(test):
                    return len(test)==len(ref) and all(abs(l-u)<=tol and abs(d-v)<=tol for (l,d),(u,v) in zip(test,ref))
                if not (same(pair) or same(pair[::-1])):issues.append('轴段长度或直径差异')
            if not hits or len(hits)>1 and len(hits[0]['steps'])==len(hits[1]['steps']):issues.append('轴系缺失或方向多解')
    result['accessories']=[dict(at=[x,y],text=s,types=categories(s)) for x,y,s in tokens if categories(s)]
    if 'assembly' in p:
        result['assembly']=graph(tokens,leaders,p['assembly'],instances)
        issues.extend(result['assembly']['issues'])
        if 'section' in result:
            from shapely.geometry import Point
            # 用引线直接落入的填充区建立候选归属，外框内命中不算。
            shapes={}
            for e in hatches:
                if len(e.paths)==1:
                    for path in from_hatch(e):
                        poly=Polygon([(v.x,v.y) for v in path.flattening(.02)])
                        if poly.is_valid:shapes[e.dxf.handle]=poly
            for row in result['assembly']['rows']:
                for tag in row['tags']:
                    if tag['tip']:tag['regions']=[h for h,poly in shapes.items() if poly.contains(Point(tag['tip']))]
    if not tokens:issues.append('无文字证据')
    if digest(f)!=original:raise ValueError('核查中原文件变化')
    result['issues']=list(dict.fromkeys(issues))
    return result


if __name__=='__main__':
    r=analyze(json.loads(Path(sys.argv[1]).read_text('utf-8-sig')))
    print(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2))
    sys.exit(int(bool(r['issues'])))
