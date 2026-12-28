"""建筑图面抽评与排注。尺寸为纸面毫米，原点在打印页左上角。"""
import math
import re

def place_notes(items,clear,step=2):
    """items 为 (标识,首选左上角,宽高,允许区域)。clear 检查底图占用。"""
    if not math.isfinite(step) or step<=0:
        raise ValueError("步长")
    placed={}
    for key,(x,y),(w,h),(l,t,r,b) in items:
        if key in placed or min(w,h)<=0 or not all(math.isfinite(a) for a in (x,y,w,h,l,t,r,b)):
            raise ValueError("标识或候选框")
        nx,ny=math.floor((r-l-w)/step),math.floor((b-t-h)/step)
        if min(nx,ny)<0 or (nx+1)*(ny+1)>200000:
            raise ValueError("窗口过小或搜索网格过密")
        pts={(l+i*step,t+j*step) for i in range(nx+1) for j in range(ny+1)}
        if l<=x<=r-w and t<=y<=b-h:
            pts.add((x,y))
        for u,v in sorted(pts,key=lambda p:((p[0]-x)**2+(p[1]-y)**2,p[1],p[0])):
            rect=(u,v,u+w,v+h)
            if all(u+w<=a or v+h<=c or u>=d or v>=e for a,c,d,e in placed.values()) and clear(rect):
                placed[key]=rect
                break
        else:
            raise ValueError("无空位："+str(key))
    return placed

def product_fit(code,depth,nominal,variation,table,source):
    """从已核产品表读取包络，未知位移只报告静态匹配。"""
    lo,hi=table[code,depth]
    delta=0 if variation is None else variation
    if not source.strip() or not all(math.isfinite(x) for x in (depth,lo,hi,nominal,delta)) or min(depth,lo,nominal)<=0 or hi<lo or delta<0:
        raise ValueError("缺少产品依据或输入不合法")
    return dict(来源=source,范围=[lo,hi],仅静态=variation is None,匹配=lo<=nominal-delta and nominal+delta<=hi)

def review(page,groups,target=None):
    """基于可搜索 PDF 文字层。groups 为预先确定的专业信息正则列表。"""
    if not groups or (target is not None and (not math.isfinite(target) or target<=0)):
        raise ValueError("缺评审项或密度基准")
    words=page.get_text("words")
    if not words:
        raise ValueError("无文字层")
    w,h=page.rect.width,page.rect.height
    if page.rotation%180:
        w,h=h,w
    unit=25.4/72
    raw="".join(page.get_text().split())
    density=len(raw)*100000/(w*h*unit**2)
    missing=[k for k,expr in groups.items() if not re.search(expr,raw)]
    boxes=[]
    outside=0
    for x,y,u,v,*_ in words:
        if min(x,y,w-u,h-v)<0:
            outside+=1
        dx,dy=(u-x)*.11,(v-y)*.11
        boxes.append((x+dx,y+dy,u-dx,v-dy))
    hits=[]
    for i,(x,y,u,v) in enumerate(boxes):
        for j in range(i):
            l,t,r,b=boxes[j]
            intersection=max(0,min(u,r)-max(x,l))*max(0,min(v,b)-max(y,t))
            if intersection>.25*min((r-l)*(b-t),(u-x)*(v-y)):
                hits.append([j,i])
    n=len(words)
    small=sum(min(r-l,b-t)*unit<1.8 for l,t,r,b,*_ in words)
    parts={"覆盖":40*(1-len(missing)/len(groups)),
           "密度":20*min(1,density/target) if target else None,
           "分离":max(0,20-200*len(hits)/n),
           "边界":max(0,10-2*outside),
           "字框":10*(1-small/n)}
    total=sum(v for v in parts.values() if v is not None)
    return dict(得分=round(total*(1 if target else 1.25),1),每千平方厘米字符=round(density,2),缺项=missing,
                分项={k:round(v,2) if v is not None else None for k,v in parts.items()},交叠=hits,小字框=small,词数=n,越界=outside)
