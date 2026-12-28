"""二维减速器结构候选，所有长度按模型毫米归一。"""
from collections import defaultdict
from pathlib import Path
import math,re,unicodedata,hashlib
import ezdxf
import pymupdf


def norm(s):
    return ''.join(unicodedata.normalize('NFKC',s).split()).replace('%%c','Ø').replace('φ','Ø').replace('Φ','Ø')


def digest(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def profile(lines):
    # 同跨度的轮廓线按对称轴聚类，保留连续且有变径的阶梯段。
    groups=defaultdict(set)
    for x,y,u,v in lines:
        if abs(y-v)<.03 and abs(u-x)>1:
            groups[round(min(x,u),1),round(max(x,u),1)].add(round(y,4))
    runs=defaultdict(list)
    for (l,r),ys in groups.items():
        if len(ys)>16:continue
        for a in ys:
            for b in ys:
                if b-a>3:runs[round((a+b)/2,1)].append((l,r,round(b-a,2)))
    best=[]
    # 竖向轴肩即使被键槽切断，仍可用最外两端建立对称面。
    ends=defaultdict(list)
    for x,y,u,v in lines:
        if abs(x-u)<.03:ends[round(x,1)].extend([y,v])
    axes=defaultdict(list)
    for x,y,u,v in lines:
        if abs(x-u)<.03 and abs(y-v)>3:
            axes[round((y+v)/2,0)].append(round(x,1))
    for x,ys in ends.items():
        for m in list(axes):
            near=[v for v in ys if abs(v-m)<50]
            if near and max(near)-min(near)>3 and abs((max(near)+min(near))/2-m)<.6:axes[m].append(x)
        if max(ys)-min(ys)>3:axes[round((max(ys)+min(ys))/2,0)].append(x)
    for mid,xs in axes.items():
        if len(xs)<4:continue
        xs=sorted(set(xs))
        chain=[]
        for l,r in zip(xs,xs[1:]):
            span=max([abs(v-y) for x,y,u,v in lines if abs(x-u)<.03 and abs((y+v)/2-mid)<.65]+[0])
            ys=[y for x,y,u,v in lines if abs(y-mid)<max(.7*span,50) and abs(y-v)<.03 and min(x,u)>=l-.15 and max(x,u)<=r+.15 and abs(x-u)>.45*(r-l)]
            if len(ys)<2 or abs((min(ys)+max(ys))/2-mid)>.65:
                chain=[];continue
            chain.append((l,r,round(max(ys)-min(ys),2)))
            if len(chain)>len(best) and len(set(z[2] for z in chain))>1:best=chain.copy()

    for axis,rows in runs.items():
        if len(set(axes.get(round(axis,0),[])))<2:continue
        ends={}
        for l,r,d in sorted(rows):
            path=ends.get(l,[])+[(l,r,d)]
            if len(path)>len(ends.get(r,[])):ends[r]=path
            if len(path)>len(best) and len(set(z[2] for z in path))>=2:best=path
    return best if len(best)>=3 else []


def read(path,page=1,scale=None,layer=None):
    path=Path(path)
    dash=defaultdict(list);lines=[];circles=defaultdict(set);dims=[];warnings=[];hatches=0;words=[]
    def ring(x,y,d):
        if d>1:circles[round(x,1),round(y,1)].add(round(d,2))
    if path.suffix.lower()=='.dxf':
        doc=ezdxf.readfile(path)
        if doc.units!=4 or page!=1 or scale not in (None,1):raise ValueError('只接受毫米模型空间原大 DXF')
        def visit(entities,depth):
            nonlocal hatches
            if depth>12:raise ValueError('块嵌套')
            for e in entities:
                k=e.dxftype();a=e.dxf
                if k=='INSERT':
                    visit(e.attribs,depth+1)
                    visit(e.virtual_entities(skipped_entity_callback=lambda *args:warnings.append('未展开块实体')),depth+1)
                elif k in ('TEXT','MTEXT','ATTRIB'):words.append(norm(e.plain_text()))
                elif k=='HATCH':hatches+=1
                elif k=='DIMENSION':
                    if (a.dimtype&15) not in (0,1,3,4):continue
                    m=e.get_measurement()
                    if isinstance(m,(int,float)):
                        text=norm(a.text or '')
                        dims.append([round(abs(m),5),text,a.get('handle')])
                        if a.text==' ' or (text and '<>' not in text):warnings.append('隐藏或覆盖尺寸 '+str(a.get('handle')))
                elif k=='CIRCLE':ring(a.center.x,a.center.y,2*a.radius)
                elif layer is None or a.layer==layer:
                    if k=='LINE':lines.append((a.start.x,a.start.y,a.end.x,a.end.y))
                    elif k=='LWPOLYLINE':
                        for seg in e.virtual_entities():
                            if seg.dxftype()=='LINE':
                                t=seg.dxf;lines.append((t.start.x,t.start.y,t.end.x,t.end.y))
        visit(doc.modelspace(),0)
    elif path.suffix.lower()=='.pdf':
        if type(page)!=int or page<1:raise ValueError('页码')
        with pymupdf.open(path) as doc:
            pg=doc[page-1]
            words=[norm(s) for s in pg.get_text().splitlines()]
            if not words:warnings.append('无文字层，须独立识读')
            if scale is None:warnings.append('缺主视比例，未量 PDF 几何')
            else:
                if type(scale) not in (int,float) or not 0<scale<math.inf:raise ValueError('比例')
                k=25.4/72*scale
                for shape in pg.get_drawings():
                    parts=shape['items']
                    if len(parts)==4 and all(row[0]=='c' for row in parts):
                        box=shape['rect']
                        if abs(box.width-box.height)*k<.08 and all(abs(parts[i][-1]-parts[(i+1)%4][1])<.1 for i in range(4)):
                            ring((box.x0+box.x1)*k/2,(box.y0+box.y1)*k/2,box.width*k)
                    for row in parts:
                        if row[0]=='l' and 0<(shape['width'] or 0)<1:
                            a,b=row[1:3]
                            if abs(a.x-b.x)<.01:dash[round(a.x*k,1)].append((min(a.y,b.y)*k,max(a.y,b.y)*k))
                        if row[0]=='l' and (shape['width'] or 0)>=1:
                            a,b=row[1:3];lines.append((a.x*k,a.y*k,b.x*k,b.y*k))
    else:raise ValueError('须提供 DXF 或矢量 PDF')
    hubs=[dict(x=x,y=y,diameters=sorted(ds)) for (x,y),ds in circles.items() if len(ds)>=3]
    distances=sorted(set(round(math.hypot(i['x']-j['x'],i['y']-j['y']),2) for n,i in enumerate(hubs) for j in hubs[:n]))
    # 外围矩形孔阵仅作候选，要求同径、同列且有至少两行
    axes={}
    for x,segments in dash.items():
        seq=sorted(segments)
        for i in range(len(seq)-4):
            group=seq[i:i+5]
            lengths=[b-a for a,b in group]
            if min(lengths[::2])>3*max(lengths[1::2])>0 and abs(lengths[1]-lengths[3])<.2 and all(0<q[0]-p[1]<min(lengths[::2]) for p,q in zip(group,group[1:])):
                axes.setdefault(x,[]).append((group[0][0],group[-1][1]))
    dash_dist=sorted(set(round(x-u,2) for x in axes for u in axes if x>u and any(min(b,d)-max(a,c)>0 for a,b in axes[x] for c,d in axes[u])))
    grids=[]
    by_d=defaultdict(lambda:defaultdict(set))
    for (x,y),ds in circles.items():
        by_d[round(max(ds),1)][x].add(y)
    for d,cols in by_d.items():
        if len(cols)>100:continue
        for x in cols:
            for u in cols:
                ys=sorted(cols[x]&cols[u])
                if u>x+d and len(ys)>=2:
                    grids.append(dict(d=d,columns=[x,u],rows=ys,dx=round(u-x,2),dy=[round(b-a,2) for a,b in zip(ys,ys[1:])]))
    shafts=profile(lines) if len(lines)<3000 else []

    s='|'.join(words)
    if '装配图' in s or ('技术特性' in s and ('箱内传动比' in s or '箱盖' in s)):kind='assembly'
    elif '齿数' in s and '模数' in s:kind='gear'
    elif re.search(r'(输出轴|低速轴|输入轴|高速轴|轴承轴颈|轴段键槽断面)',s) or shafts:kind='shaft'
    elif '箱座' in s or '箱盖' in s:kind='housing'
    else:kind='unknown'
    if kind!='shaft':shafts=[]
    elif len(lines)>=3000:warnings.append('轴段搜索超出预算，须分视图')
    if kind=='shaft' and shafts and dims:
        for l,r,d in shafts:
            for label,value in [('段长',r-l),('轴径',d)]:
                if not any(abs(m-value)<.11 for m,_,_ in dims):warnings.append(f'无同值原生尺寸 {label}{value:g}')
    return dict(kind=kind,sha256=digest(path),page=page,words=words,grids=grids,dash_distances=dash_dist,hubs=hubs,distances=distances,
                steps=shafts,length=round(shafts[-1][1]-shafts[0][0],2) if shafts else None,
                hatches=hatches,dimensions=dims,warnings=warnings)
