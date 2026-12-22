"""按已核纸样建立可编辑横向布局。图框和签栏尺寸由项目提供。"""
from pathlib import Path
import math
import sys
import ezdxf

FORMATS = {"A1":(841,594),"A2":(594,420),"A3":(420,297)}


def sheet(size, margins, title, path):
    w,h = FORMATS[size]
    left,bottom,right,top = margins
    tw,th = title
    if not all(math.isfinite(x) and x>0 for x in [*margins,*title]) or (
            left+right+tw>=w or bottom+top+th>=h):
        raise ValueError("边距或标题栏超幅")
    doc = ezdxf.new("R2013", setup=True)
    doc.units = 4
    doc.layers.add("FRAME",lineweight=50)
    doc.layers.add("TITLE",lineweight=25)
    layout = doc.layouts.new("MECH_"+size)
    layout.page_setup(size=(w,h),units="mm",margins=(0,0,0,0),scale=(1,1))
    for layer,x,y in [("FRAME",left,h-top),("TITLE",w-right-tw,bottom+th)]:
        layout.add_lwpolyline([(x,bottom),(w-right,bottom),(w-right,y),(x,y)],
                              close=True,dxfattribs={"layer":layer})
    with Path(path).open("x",encoding="utf8") as stream:
        doc.write(stream)
    check = ezdxf.readfile(path).layouts.get("MECH_"+size)
    if len(check.query("LWPOLYLINE"))!=2 or (check.dxf.paper_width,check.dxf.paper_height)!=(w,h):
        raise ValueError("回读失败")


if __name__=="__main__":
    sheet(sys.argv[1],list(map(float,sys.argv[2:6])),list(map(float,sys.argv[6:8])),sys.argv[8])
