"""斜插直尺杆、水平安装面，模型坐标以毫米计。"""
from math import isfinite
from reducer95 import need, value


def gauge(doc, cfg):
    need(doc.units == 4, "需要毫米模型")
    model = doc.modelspace()
    errors = []

    def line(handle):
        e = doc.entitydb.get(handle)
        need(e is not None and e.dxftype() == "LINE" and
             e.dxf.owner == model.layout_key, "须选模型直线")
        a,b = e.dxf.start,e.dxf.end
        need(all(isfinite(v) for v in (*a,*b)) and abs(a.z)+abs(b.z)<1e-7
             and a.distance(b)>1e-7, "无效的平面直线")
        return a,b

    base,end = line(cfg["安装面"])
    need(abs(base.y-end.y)<1e-7, "安装面须水平")
    tip,top = sorted(line(cfg["杆边"]),key=lambda p:p.y)
    u = (top-tip).normalize()
    need(u.y > 0, "尺杆不得水平")
    low,high = map(value,cfg["油位"])
    tol = value(cfg["读数容差"])
    need(0<low<high and 0<=tol<(high-low)/2,"油位或容差无效")
    points=[]
    for key,level in (("下刻线",low),("上刻线",high)):
        a,b=line(cfg[key])
        p=(a+b)*.5
        points.append(p)
        if abs((a-b).normalize().dot(u))>1e-5 or min(
            (v-tip).cross(u).magnitude for v in (a,b))>1e-5 or not (
            0<(p-tip).dot(u)<tip.distance(top)):
            errors.append(key+"未正确落在尺杆上")
        if abs(p.y-base.y-level)>tol+1e-7:
            errors.append(key+"标高不符")
    if abs(points[0].distance(points[1])-(high-low)/u.y)>2*tol/u.y+1e-7:
        errors.append("刻线斜距不符")
    for field in ("要求隔离套","实有隔离套","手柄","螺纹","密封垫","局部视图完整"):
        need(type(cfg[field]) is bool, "缺选型或读图证据")
    if cfg["要求隔离套"] != cfg["实有隔离套"]:
        errors.append("隔离套形式不符")
    for k in ("手柄","螺纹","密封垫","局部视图完整"):
        if not cfg[k]:
            errors.append(k+"未核实")
    a,b=map(value,cfg["尺杆轴向包络"])
    need(a<b and cfg["邻轮齿宽区间"],"缺轴向避让数据")
    gaps=[]
    for span in cfg["邻轮齿宽区间"]:
        c,d=map(value,span)
        need(c<d,"齿宽无效")
        gaps.append(max(a-d,c-b))
    if min(gaps)<=0:
        errors.append("轴向包络相交，须另测径向净距和抽拔轨迹")
    return dict(问题=errors,刻线高度=[p.y-base.y for p in points],
                沿杆间距=points[0].distance(points[1]),轴向分离量=gaps)
