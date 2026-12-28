"""二维建筑连接件，局部坐标左下角为基点，安装尺寸由调用方输入。"""
from math import isfinite
from hashlib import sha256

PARTS=("固定片","角码","锚栓","压条","背衬棒","密封胶","垫块","合页","多腔框","扣盖")

def insert(space,kind,at,w,h,angle=0,layer="0",mirror=False):
    if kind not in PARTS or not all(isfinite(i) for i in (*at,w,h,angle)) or min(w,h)<=0:
        raise ValueError("连接件类型或尺寸无效")
    if kind in ("背衬棒","合页") and w!=h:
        raise ValueError("圆棒或合页须用方形包络")
    doc=space.doc
    if layer not in doc.layers:
        raise ValueError("未知图层")
    key=sha256(repr((float(w),float(h))).encode()).hexdigest()[:12]
    name="RJ1_"+kind+"_"+key
    if name not in doc.blocks:
        b=doc.blocks.new(name)
        def p(x,y): return (x*w,y*h)
        def path(*points,closed=False):
            b.add_lwpolyline([p(*t) for t in points],close=closed)
        def box(x,y,u,v):
            path((x,y),(u,y),(u,v),(x,v),closed=True)
        def ring(x,y,r):
            b.add_circle(p(x,y),r*min(w,h))
        if kind=="固定片":
            path((0,0),(.55,0),(.67,.8),(1,.8),(1,1),(.62,1),(.5,.2),(0,.2),closed=True)
        elif kind=="角码":
            path((0,0),(1,0),(1,.1),(.09,.1),(.09,1),(0,1),closed=True)
        elif kind=="锚栓":
            box(.1,.33,.96,.67)
            box(.08,.06,.13,.94)
            path((0,.25),(.04,.15),(.08,.15),(.08,.85),(.04,.85),(0,.75),closed=True)
            path((.96,.33),(1,.5),(.96,.67))
            for j in range(7):
                u=.49+j*.065
                path((u,.24),(u+.04,.76))
        elif kind=="压条":
            path((0,0),(.15,.7),(.9,.7),(1,1),(.11,1),(0,.3),closed=True)
        elif kind=="背衬棒":
            ring(.5,.5,.5)
            ring(.5,.5,.33)
        elif kind=="密封胶":
            a=b.add_hatch(color=7)
            a.paths.add_polyline_path([p(0,0),p(1,0),p(0,1)],is_closed=True)
        elif kind=="垫块":
            box(0,0,1,1)
            for i in range(5):
                path((i/5,0),((i+1)/5,1))
        elif kind=="合页":
            ring(.5,.5,.22)
            ring(.5,.5,.1)
            box(0,.44,.3,.56)
            box(.7,.44,1,.56)
        elif kind=="多腔框":
            box(0,0,1,1)
            for x,u in [(.05,.28),(.33,.65),(.7,.95)]:
                box(x,.08,u,.92)
            path((.33,.4),(.65,.4))
            path((.33,.6),(.65,.6))
        else:
            path((0,0),(0,1),(1,1),(1,0),(.91,0),(.91,.84),(.09,.84),(.09,0),closed=True)
    return space.add_blockref(name,at,dxfattribs={"rotation":angle,"layer":layer,"xscale":-1 if mirror else 1})

def opening(code,schedule,width,height,gaps):
    """按左、右、下、上净缝校核洞口并返回框外包尺寸。"""
    if tuple(schedule[code])!=(width,height) or len(gaps)!=4:
        raise ValueError("洞口与表不一致或缺少缝宽")
    a,b,c,d=gaps
    if not all(isfinite(i) and i>=0 for i in (*gaps,width,height)) or width<=a+b or height<=c+d:
        raise ValueError("安装缝超出洞口")
    return width-a-b,height-c-d
