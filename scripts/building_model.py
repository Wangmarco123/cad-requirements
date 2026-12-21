"""Confirmed local mm geometry. Boxes with openings in local axes."""
import json
import math
import re
import sys
from pathlib import Path
from shapely.geometry import box
from shapely.affinity import rotate, translate
from shapely.ops import unary_union
from shapely.strtree import STRtree


def numbers(values, n):
    if len(values) != n or any(type(x) not in (int,float) or not math.isfinite(x) for x in values):
        raise ValueError('坐标或尺寸无效')
    return values


def align(controls, tolerance):
    """At least three paired non-collinear points. No scale or reflection."""
    numbers([tolerance],1)
    pairs = [(complex(*numbers(p,2)),complex(*numbers(q,2))) for p,q in controls]
    if len(pairs)<3 or tolerance<0:
        raise ValueError('控制点或容差不足')
    a,b = pairs[0]
    u,v = max(pairs,key=lambda pair:abs(pair[0]-a))
    if u==a or v==b or max(abs(((p-a)/(u-a)).imag) for p,q in pairs)<1e-6:
        raise ValueError('轴网退化')
    r = (v-b)/(u-a)
    r /= abs(r)
    t = b-r*a
    err = max(abs(r*p+t-q) for p,q in pairs)
    if err>tolerance:
        raise ValueError('轴网残差超限，查比例、镜像和同名轴')
    return [t.real,t.imag,math.degrees(math.atan2(r.imag,r.real)),err]


def levels(rows):
    out = {}
    for zone, floor, z, height, top in rows:
        numbers([z,height,top],3)
        key = (zone,floor)
        if not zone or not floor or key in out or height<=0 or abs(z+height-top)>1e-6:
            raise ValueError('分区层高冲突')
        out[key]=(z,top)
    for zone in {k[0] for k in out}:
        spans = sorted(v for k,v in out.items() if k[0]==zone)
        if any(abs(a[1]-b[0])>1e-6 for a,b in zip(spans,spans[1:])):
            raise ValueError('分区楼层断开或重叠')
    return out


def slices(c):
    x,y,z,w,d,h = numbers(c['box'],6)
    angle, = numbers([c.get('angle',0)],1)
    if min(w,d,h)<=0:
        raise ValueError('非正尺寸')
    cuts = []
    edges = {0,h}
    for hole in c.get('holes',[]):
        a,b,k,p,q,l = numbers(hole,6)
        if min(a,b,k)<0 or min(p,q,l)<=0 or a+p>w or b+q>d or k+l>h:
            raise ValueError('洞口越界')
        if not ((b==0 and q==d) or (a==0 and p==w) or (k==0 and l==h)):
            raise ValueError('非贯通洞')
        shape=box(a,b,a+p,b+q)
        if any(min(k+l,e)>max(k,s) and shape.intersection(g).area>0 for s,e,g in cuts):
            raise ValueError('开洞重叠')
        edges.update([k,k+l])
        cuts.append((k,k+l,shape))
    result=[]
    steps=sorted(edges)
    for low,high in zip(steps,steps[1:]):
        geom=box(0,0,w,d).difference(unary_union([g for s,e,g in cuts if s<=low<e]))
        if geom.is_empty:
            raise ValueError('洞口切断整个截面')
        result.append((z+low,z+high,translate(rotate(geom,angle,origin=(0,0)),x,y)))
    return result


def section(parts, axis, at):
    """Horizontal or vertical cut in world axes, with holes."""
    from shapely.geometry import LineString
    numbers([at],1)
    if axis not in 'xyz' or len(axis)!=1:
        raise ValueError('剖切方向错误')
    result=[]
    for lo,hi,g in parts:
        if axis=='z':
            if lo<=at<hi:
                result.append(g)
            continue
        x,y,u,v=g.bounds
        line=LineString([(at,y-1),(at,v+1)] if axis=='x' else [(x-1,at),(u+1,at)])
        cut=g.intersection(line)
        for piece in getattr(cut,'geoms',[cut]):
            if piece.length:
                i=int(axis=='x')
                result.append(box(piece.bounds[i],lo,piece.bounds[i+2],hi))
    return unary_union(result)


def analyze(data):
    levels_by_key=levels(data['levels'])
    report=dict(grids=[align(g['pairs'],g['tol']) for g in data['grids']],
                volumes={}, collisions=[], unsupported=[], differences=[])
    solids={}
    seen=set()
    for c in data['parts']:
        name=c['id']
        if not re.fullmatch('[A-Za-z0-9_-]{1,48}',name) or name.upper() in seen or not c['source'].strip():
            raise ValueError('构件编号或来源错误')
        seen.add(name.upper())
        z,top=levels_by_key[c['zone'],c['floor']]
        if not (z<=c['box'][2]<top) and not c.get('offsetReason','').strip():
            raise ValueError('跨层或降板缺依据')
        pieces=solids[name]=slices(c)
        report['volumes'][name]=sum((b-a)*g.area for a,b,g in pieces)
    if not solids or not report['grids']:
        raise ValueError('缺少构件或轴网')
    names=list(solids)
    footprints=[unary_union([p[2] for p in solids[n]]) for n in names]
    tree=STRtree(footprints)
    for i,shape in enumerate(footprints):
        n=names[i]
        for j in tree.query(shape):
            if j<=i:
                continue
            m=names[j]
            vol=sum(max(0,min(b,d)-max(a,c))*g.intersection(f).area
                    for a,b,g in solids[n] for c,d,f in solids[m] if min(b,d)>max(a,c))
            if vol>1e-6:
                report['collisions'].append([n,m,vol])
    for c in data['parts']:
        n=c['id']
        a,_,g=solids[n][0]
        for m in c.get('supports',[]):
            if not any(abs(end-a)<1e-6 and g.intersection(poly).area>0 for _,end,poly in solids[m]):
                report['unsupported'].append([n,m])
    for view in data.get('views',[]):
        from shapely.geometry import Polygon
        reference=Polygon(view['outer'],view.get('holes',[]))
        tol,=numbers([view['areaTol']],1)
        if not reference.is_valid or reference.area<=0 or tol<0:
            raise ValueError('源图截面或容差错误')
        actual=section(solids[view['id']],view['axis'],view['at'])
        delta=actual.symmetric_difference(reference).area
        if delta>tol:
            report['differences'].append([view['id'],view['axis'],view['at'],delta])
    return report


def script(data):
    """Generate fixed AutoCAD commands, no input expressions or paths."""
    analyze(data)
    lines=['_.AUNITS','0','_.ANGBASE','0','_.ANGDIR','0','_.UCS','_World','_.OSMODE','0','_.CMDECHO','0','_.DELOBJ','1']
    def point(*args):
        return ','.join(format(x,'.12f') for x in args)
    def solid(x,y,z,w,d,h):
        lines.extend(['_.BOX',point(x,y,z),point(x+w,y+d,z),format(h,'.12f')])
    for c in data['parts']:
        x,y,z,w,d,h=c['box']
        lines.extend(['_.-LAYER','_Make','BIM_'+c['id'],''])
        solid(x,y,z,w,d,h)
        lines.append('(setq bimhost (entlast))')
        for a,b,k,p,q,l in c.get('holes',[]):
            solid(x+a,y+b,z+k,p,q,l)
            lines.extend(['_.SUBTRACT','!bimhost','','_Last','','(setq bimhost (entlast))'])
        if c.get('angle'):
            lines.extend(['_.ROTATE','!bimhost','',point(x,y,z),format(c['angle'],'.12f')])
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    data=json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
    result=analyze(data)
    print(json.dumps(result,ensure_ascii=False))
    if len(sys.argv)>2:
        with Path(sys.argv[2]).open('x',encoding='ascii') as out:
            out.write(script(data))
    sys.exit(int(any(result[k] for k in ('collisions','unsupported','differences'))))
