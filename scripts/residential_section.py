"""住宅节点剖面。输入为毫米，图案按出图比例控制。"""
import math

def texture(space,origin,width,height,kind,scale,layer="0"):
    """矩形剖面材质。边界由调用方绘制，避免叠线。"""
    x,y=origin
    if not all(math.isfinite(v) for v in (x,y,width,height,scale)) or min(width,height,scale)<=0:
        raise ValueError("无效材料范围或比例")
    name,step={"砌体":("ANSI31",.49),"混凝土":("AR-CONC",.014),
               "砂浆":("ANSI31",.34),"土":("EARTH",.12),
               "保温":("ANSI37",.46)}[kind]
    hatch=space.add_hatch(color=7,dxfattribs={"layer":layer})
    hatch.set_pattern_fill(name,color=7,scale=scale*step,angle=90 if kind=="砂浆" else 0)
    hatch.paths.add_polyline_path([(x,y),(x+width,y),(x+width,y+height),(x,y+height)],is_closed=True)
    return hatch

def turn(space,start,corner,end,radius,layer="0"):
    """沿水平和竖直基层连续转折，含相切四分之一圆弧。"""
    x,y=start
    a,b=corner
    u,v=end
    if not all(math.isfinite(i) for i in (x,y,a,b,u,v,radius)) or y!=b or u!=a or not 0<radius<min(abs(a-x),abs(v-b)):
        raise ValueError("转角或半径超界")
    dx=math.copysign(radius,a-x)
    dy=math.copysign(radius,v-b)
    return space.add_lwpolyline([(x,y,0),(a-dx,b,math.copysign(math.sqrt(2)-1,dx*dy)),(a,b+dy,0),(u,v,0)],format="xyb",dxfattribs={"layer":layer})

def detail_index(space,center,number,sheet,scale,style="Standard",layer="0"):
    from ezdxf.enums import TextEntityAlignment
    x,y=center
    if not all(math.isfinite(i) for i in (x,y,scale)) or scale<=0 or any(not str(i).isdigit() or len(str(i))>2 for i in (number,sheet)):
        raise ValueError("索引使用一至两位数字和正比例")
    r=5*scale
    opts={"layer":layer}
    space.add_circle(center,r,dxfattribs=opts)
    space.add_line((x-r,y),(x+r,y),dxfattribs=opts)
    for z,label in [(1,number),(-1,sheet)]:
        space.add_text(str(label),height=2.35*scale,dxfattribs=dict(opts,style=style)).set_placement((x,y+z*2.2*scale),align=TextEntityAlignment.MIDDLE_CENTER)

def reconcile(targets,refs):
    targets=list(targets)
    if len(targets)!=len(set(targets)) or set(refs)-set(targets):
        raise ValueError("详图重号或索引无对应图")
    return set(targets)-set(refs)
