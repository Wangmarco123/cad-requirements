"""由已核尺寸生成可编辑俯视块、卡片及图框底稿。"""
import json
import sys
from pathlib import Path
import ezdxf
from fixture import positive, require


def build(data, output):
    require(not Path(output).exists(),"禁止覆盖")
    d=ezdxf.new("R2010",setup=True)
    d.units=4
    d.styles.new("CN",dxfattribs={"font":"simsun.ttc"})
    for layer,width in [("OUTLINE",50),("FORM",25),("NOTE",25)]:
        d.layers.add(layer,lineweight=width)
    def rect(b,x,y,w,h,layer="OUTLINE"):
        b.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={"layer":layer})
    def label(b,x,y,t):
        b.add_text(t,dxfattribs={"style":"CN","height":3,"layer":"NOTE","insert":(x,y)})
    for item in data:
        name,kind,dims,source=item
        require(source.strip() and name.strip() and not d.blocks.get(name),"缺来源或重复代号")
        positive(*dims)
        b=d.blocks.new(name)
        def circle(x,y,r):
            b.add_circle((x,y),r,dxfattribs={"layer":"OUTLINE"})
        if kind in ("定位销","支承钉","钻套"):
            outer,inner=dims
            require(outer>inner,"直径次序")
            circle(0,0,outer/2)
            circle(0,0,inner/2)
        elif kind in ("压板","定向键","对刀块","铰链压板"):
            l,w,hole,pitch=dims
            require(hole<w and hole<pitch and pitch+hole<l,"孔距或孔边")
            rect(b,-l/2,-w/2,l,w)
            for x in (-pitch/2,pitch/2):
                circle(x,0,hole/2)
        elif kind=="削边销":
            import math
            diameter,width=dims
            require(diameter>width,"削边宽度")
            r=diameter/2
            y=width/2
            x=math.sqrt(r*r-y*y)
            ang=math.degrees(math.asin(y/r))
            for a in (0,180):
                b.add_arc((0,0),r,a-ang,a+ang,dxfattribs={"layer":"OUTLINE"})
            for h in (-y,y):
                b.add_line((-x,h),(x,h),dxfattribs={"layer":"OUTLINE"})
        elif kind=="V形块端面":
            w,h,depth=dims
            require(depth<h and depth*2<w,"90度V槽")
            b.add_lwpolyline([(0,0),(w,0),(w,h),(w/2+depth,h),(w/2,h-depth),
                              (w/2-depth,h),(0,h)],close=True,dxfattribs={"layer":"OUTLINE"})
        elif kind in ("塞尺","T形螺栓头","螺旋压紧头"):
            l,w=dims
            rect(b,-l/2,-w/2,l,w)
        else:
            raise ValueError("未定义投影 "+kind)
        b.add_attdef("SOURCE",(0,-5),text=source,dxfattribs={"style":"CN","height":2.5,"flags":1})
    for idx,(title,headers) in enumerate([
        ("机械加工工艺过程卡",["工序号","工序名称","工序内容","设备","工艺装备","工时"]),
        ("机械加工工序卡",["工步","工步内容","刀量具","转速","进给","切深","次数","工时"]),
        ("计算说明书核对表",["工序","计算项","公式及依据","代入值","结果","单位","复核位置"])]):
        b=d.blocks.new(title)
        rect(b,0,0,400,270)
        label(b,165,260,title)
        for i,key in enumerate(["零件名称","图号","材料","毛坯","工序号","页次"]):
            b.add_attdef("F"+str(i),(i*65+3,245),text=key,dxfattribs={"style":"CN","height":3})
        top=130 if idx==1 else 230
        if idx==1:
            rect(b,0,top,400,108,"FORM")
            label(b,4,230,"工序简图")
        for j,t in enumerate(headers):
            x=j*400/len(headers)
            rect(b,x,0,400/len(headers),top,"FORM")
            label(b,x+2,top-7,t)
        for y in range(10,top,10):
            b.add_line((0,y),(400,y),dxfattribs={"layer":"FORM"})
    for title in ("毛坯图","铣床夹具装配图","钻床夹具装配图","车床夹具装配图","镗床夹具装配图","夹具体零件图"):
        b=d.blocks.new(title)
        rect(b,0,0,564,410)
        rect(b,384,0,180,42)
        for i,key in enumerate([title,"图号","比例","材料"]):
            b.add_attdef("T"+str(i),(389,34-i*9),text=key,dxfattribs={"style":"CN","height":3})
        if "装配" in title:
            x=384
            for key,width in zip(["序号","代号","名称","数量","材料","单重","总重","备注"],[14,34,38,14,25,16,16,23]):
                rect(b,x,42,width,70,"FORM")
                label(b,x+1,45,key)
                x+=width
            for y in range(52,112,10):
                b.add_line((384,y),(564,y),dxfattribs={"layer":"FORM"})
    for title in ("夹紧力方向","进给方向","支承接触"):
        b=d.blocks.new(title)
        if title=="支承接触":
            b.add_lwpolyline([(0,0),(-3,-5),(3,-5)],close=True,dxfattribs={"layer":"FORM"})
        else:
            b.add_line((-16,0),(0,0),dxfattribs={"layer":"FORM"})
            if title=="夹紧力方向":
                b.add_solid([(0,0),(-5,1),(-5,-1)],dxfattribs={"layer":"OUTLINE"})
            else:
                b.add_lwpolyline([(-5,1),(0,0),(-5,-1)],dxfattribs={"layer":"FORM"})
    d.saveas(output)


if __name__=="__main__":
    build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")),sys.argv[2])
