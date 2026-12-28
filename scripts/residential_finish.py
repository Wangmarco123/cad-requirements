"""住宅细部。全部几何采用图中毫米，构造数据由项目提供。"""
from math import cos, sin, radians, ceil, isfinite
from hashlib import sha256
from shapely.geometry import box, Polygon
from shapely.affinity import rotate, translate
from residential_complex import pos

CATALOG=("双人床","单人床","衣柜","沙发","茶几","电视柜","餐桌","冰箱","洗衣机",
         "洗菜盆","面盆","双灶","坐便器","淋浴","地漏","窗扇","栏杆","扶手剖面","窗框剖面")


def primitives(kind,w,h,options):
    """按局部坐标生成原生多段线、圆和椭圆。"""
    pos(w)
    pos(h)
    if kind not in CATALOG:
        raise ValueError(kind)
    out=[]
    def poly(*points):
        out.append(("P",[(x*w,y*h,0) for x,y in points],False))
    def rect(x=0,y=0,a=1,b=1,r=0):
        x,y,a,b=x*w,y*h,a*w,b*h
        d=min(a,b)*r
        u=.414213562373095
        if d:
            pts=[(x+d,y,0),(x+a-d,y,u),(x+a,y+d,0),(x+a,y+b-d,u),
                 (x+a-d,y+b,0),(x+d,y+b,u),(x,y+b-d,0),(x,y+d,u)]
        else:
            pts=[(x,y,0),(x+a,y,0),(x+a,y+b,0),(x,y+b,0)]
        out.append(("P",pts,True))
    def ring(x,y,r):
        out.append(("C",(w*x,h*y),r*min(w,h)))
    def oval(x,y,a,b):
        out.append(("E",(w*x,h*y),(w*a,h*b)))
    if kind in ("双人床","单人床"):
        rect()
        rect(.035,.035,.93,.89,.045)
        n=2 if kind=="双人床" else 1
        for j in range(n):
            rect(.08+j*.44,.705,.84/n-.02,.18,.17)
        poly((.04,.65),(.69,.65),(.965,.48))
        poly((.69,.65),(.69,.48),(.965,.48))
        poly((.04,.595),(.69,.595))
    if kind in ("衣柜","电视柜"):
        rect()
        n=options.get("分格",3)
        if type(n)!=int or not 1<=n<=32:
            raise ValueError("分格")
        for j in range(1,n):
            poly((j/n,0),(j/n,1))
        if kind=="衣柜":
            for j in range(n):
                poly((j/n,.88),((j+.5)/n,.15),((j+1)/n,.88))
        else:
            rect(.22,.37,.56,.25)
    if kind=="沙发":
        rect(r=.09)
        rect(.06,.76,.88,.19,.12)
        for x in (.025,.855):
            rect(x,.04,.12,.7,.2)
        for j in range(3):
            rect(.155+j*.233,.055,.225,.665,.11)
    if kind=="茶几":
        rect(r=.18)
        rect(.055,.09,.89,.82,.16)
    if kind=="餐桌":
        rect(.07,.23,.86,.54,.1)
        for x in (.16,.56):
            for y in (0,.78):
                rect(x,y,.28,.22,.18)
                poly((x+.03,y+.11),(x+.25,y+.11))
    if kind in ("冰箱","洗衣机"):
        rect(r=.045)
        if kind=="冰箱":
            rect(.04,.05,.92,.11)
            poly((.12,.11),(.45,.11))
            poly((.1,.24),(.9,.93))
        else:
            for r in (.345,.275):
                ring(.5,.43,r)
            rect(.06,.82,.88,.13)
            ring(.82,.885,.035)
    if kind in ("面盆","洗菜盆"):
        rect(r=.065)
        if kind=="面盆":
            oval(.5,.42,.38,.31)
            ring(.5,.5,.046)
        else:
            for i in (.055,.525):
                rect(i,.08,.42,.7,.12)
                ring(i+.21,.43,.047)
        rect(.464,.65,.072,.27,.08)
        for x in (.36,.64):
            ring(x,.865,.04)
    if kind=="双灶":
        rect(r=.06)
        for x in (.25,.75):
            for r in (.24,.14):
                ring(x,.56,r)
            ring(x,.115,.04)
            for t in range(4):
                a=radians(t*90)
                poly(*[(x+r*cos(a)*min(w,h)/w,.56+r*sin(a)*min(w,h)/h) for r in (.18,.313)])
    if kind=="坐便器":
        rect(.03,.74,.94,.26,.11)
        oval(.5,.385,.435,.373)
        oval(.5,.385,.296,.269)
        ring(.5,.87,.053)
    if kind=="地漏":
        rect()
        ring(.5,.5,.42)
        for i in range(1,6):
            poly((.24,.5+(i-3)*.12),(.76,.5+(i-3)*.12))
    if kind=="淋浴":
        rect()
        poly((0,0),(.5,.5),(1,0))
        poly((0,1),(.5,.5),(1,1))
        ring(.5,.5,.065)
        poly((.72,.99),(.72,.8))
        ring(.72,.76,.065)
    if kind=="窗扇":
        frame=pos(options["框宽"])
        n=options["分格"]
        if type(n)!=int or not 1<=n<=16 or 2*frame>=min(w/n,h):
            raise ValueError("窗框与分格冲突")
        rect()
        for i in range(n):
            left=i/n+frame/w
            right=(i+1)/n-frame/w
            rect(left,frame/h,right-left,1-2*frame/h)
            if i in options.get("开启",[0]):
                poly((left,frame/h),(right,.5),(left,1-frame/h))
    if kind=="栏杆":
        edge=pos(options["边距"])
        pitch=pos(options["最大间距"])
        if 2*edge>=min(w,h):
            raise ValueError("栏杆尺寸")
        count=ceil((w-2*edge)/pitch)
        if count>2000:
            raise ValueError("分格过多")
        rect()
        poly((0,edge/h),(1,edge/h))
        poly((0,1-edge/h),(1,1-edge/h))
        for j in range(count+1):
            x=(edge+(w-2*edge)*j/count)/w
            poly((x,edge/h),(x,1-edge/h))
    if kind=="扶手剖面":
        rect(.29,.075,.42,.8)
        rect(0,.86,1,.14,.35)
        rect(.04,0,.92,.075)
    if kind=="窗框剖面":
        rect()
        rect(.065,.065,.87,.87)
        poly((.35,.07),(.35,.63),(.68,.63),(.68,.93))
        poly((.68,.07),(.68,.41),(.35,.41))
    return out


def place(space,kind,xy,w,h,angle=0,layer="0",**options):
    doc=space.doc
    if not isfinite(angle) or layer not in doc.layers:
        raise ValueError("图层或旋转")
    key="RF_"+kind+"_"+sha256(repr((w,h,sorted(options.items()))).encode()).hexdigest()[:12]
    if key not in doc.blocks:
        shapes=primitives(kind,w,h,options)
        block=doc.blocks.new(key)
        for op,a,b in shapes:
            if op=="C":
                block.add_circle(a,b)
            elif op=="E":
                rx,ry=b
                block.add_ellipse(a,(rx,0) if rx>=ry else (0,ry),min(rx,ry)/max(rx,ry))
            else:
                block.add_lwpolyline(a,format="xyb",close=b)
    return space.add_blockref(key,xy,dxfattribs={"rotation":angle,"layer":layer})


def clearance(room, furniture, swings):
    """矩形家具包络对房间与门扇扫掠保守筛查，门扇可顺逆转。"""
    occupied=[]
    errors=[]
    for x,y,angle,sweep,r in swings:
        if not 0<abs(sweep)<=180:
            raise ValueError("开启角")
        n=ceil(abs(sweep))
        radius=pos(r)/cos(radians(sweep/(2*n)))
        pts=[radians(angle+sweep*i/n) for i in range(n+1)]
        occupied.append(("门扇",Polygon([(x,y)]+[(x+radius*cos(a),y+radius*sin(a)) for a in pts])))
    for name,x,y,w,h,a in furniture:
        p=translate(rotate(box(0,0,pos(w),pos(h)),a,origin=(0,0)),x,y)
        if not room.covers(p):
            errors.append((name,"越界"))
        errors.extend((name,k) for k,q in occupied if p.intersection(q).area>1e-5)
        occupied.append((name,p))
    return errors


def intervals(start,end,hidden):
    """分格线在窗口、门洞、凸出构件处断开。"""
    if start>=end:
        raise ValueError("边界")
    for a,b in sorted(hidden):
        if a>=b:
            raise ValueError("遮挡范围")
        if a>start:
            yield start,min(a,end)
        start=max(start,b)
        if start>=end:
            return
    if start<end:
        yield start,end

def build_up(layers, length, upstand, return_length):
    """提供有依据的屋面层表及沿墙泛水，返回剖切命令和引注锚点。"""
    pos(length)
    pos(upstand)
    if not 0<return_length<length:
        raise ValueError("收头长度")
    paths=[]
    anchors=[]
    y=0
    membrane=[]
    for name,t,style in layers:
        pos(t)
        if not name.strip() or style not in ("剖","框","防水"):
            raise ValueError("缺材料或表达方式")
        if style=="防水":
            membrane.append(y)
        paths.append(["剖" if style=="剖" else "框",0,y,length,t])
        anchors.append((name,length/2,y+t/2))
        y+=t
    if len(membrane)!=1:
        raise ValueError("指定一道主防水上翻基准")
    paths.append(["线",[0,membrane[0]],[length,membrane[0]],[length,y+upstand],
                  [length+return_length,y+upstand]])
    return paths,anchors
