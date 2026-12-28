"""按住宅正交墙轴、洞口、楼层与节点表派生实际视图。"""
from collections import Counter
from housing import positive


def wall(axis, thickness, holes, reverse=False):
    """墙起点及终点按坐标递增，洞口沿墙从起点量至左边。"""
    x,y,X,Y=axis
    if (X>x and Y==y):
        vertical=False
    elif Y>y and X==x:
        vertical=True
    else:
        raise ValueError("仅支持正向正交墙")
    length=X-x+Y-y
    t=positive(thickness)
    def p(a,b):
        return [x-b,y+a] if vertical else [x+a,y+b]
    result=[]
    start=0
    for a,code,w,h,sill in sorted(holes)+[[length,"",0,0,0]]:
        if a<start or a+w>length:
            raise ValueError("洞口重叠或越界")
        if a>start:
            result.append(["墙",*p(start,t/2 if vertical else -t/2),
                           t if vertical else a-start,a-start if vertical else t])
        if code:
            positive(w)
            positive(h)
            if code.startswith("M"):
                angle=90 if vertical else 0
                origin=p(a,-t/2)
                if reverse:
                    angle+=180
                    origin=p(a+w,t/2)
                result.append(["节点","平开门",[w,t,min(35,t/4)],origin,angle])
            elif code.startswith("C"):
                for b in (-t/2,0,t/2):
                    result.append(["线",p(a,b),p(a+w,b)])
            else:
                raise ValueError("门窗编码应以 M 或 C 起始")
        start=a+w
    return result


def plan(f):
    result=[]
    for idx,(axis,t,holes) in enumerate(f["墙"]):
        reverse=idx in f.get("反向墙",[])
        result.extend(wall(axis,t,holes,reverse))
        x,y,X,Y=axis
        for a,code,w,h,sill in holes:
            pos=[x+a+w/2,y-320 if y else y+350] if Y==y else [x+360,y+a+w/2]
            if code.startswith("M") and X==x:
                pos=[x+(-520 if reverse else 520),y+a+w/2]
                if idx in f.get("门号反侧",[]):
                    pos=[x+(-530 if not reverse else 530),y+a+w/2]
            result.append(["字",pos,code,2.5])
    for point,label in f["房间"]:
        result.append(["字",point,label,3])
    result.extend(f["补图"])
    return result


def facade(floors,side,parapet):
    result=[]
    z=0
    length=None
    for floor in floors:
        axis,t,holes=floor["墙"][side]
        x,y,X,Y=axis
        # 外围墙依次南、北、西、东，南北端齐外皮，东西接内皮。
        off=(floor["墙"][0][1] if side>=2 else 0)
        full=X-x+Y-y+off+(floor["墙"][1][1] if side>=2 else 0)
        if length is not None and length!=full:
            raise ValueError("错层或退台须独立表达")
        length=full
        height=positive(floor["层高"])
        result.append(["框",0,z,length,height])
        for start,code,w,h,sill in holes:
            if sill<0 or sill+h>height:
                raise ValueError("洞顶超层")
            start+=off
            a=length-start-w if side in (1,2) else start
            result.append(["框",a,z+sill,w,h])
            result.append(["线",[a+w/2,z+sill],[a+w/2,z+sill+h]])
            if code.startswith("C"):
                result.append(["线",[a,z+sill+.75*h],[a+w,z+sill+.75*h]])
        result.append(["尺寸",[length,z],[length,z+height],-550])
        z+=height
    result.extend([["框",0,z,length,positive(parapet)],["线",[-400,0],[length+400,0]],
                   ["尺寸",[0,0],[length,0],-600]])
    return result


def openings(floors):
    counts=Counter()
    table={}
    for f in floors:
        for axis,t,holes in f["墙"]:
            for a,code,w,h,s in holes:
                if table.setdefault(code,(w,h))!=(w,h):
                    raise ValueError("同编号门窗规格冲突 "+code)
                counts[code]+=1
    rows=[["编号","宽度","高度","数量"]]+[[k,*table[k],counts[k]] for k in sorted(table)]
    result=[]
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            result.extend([["框",j*36,-i*12,36,12],["字",[j*36+18,6-i*12],str(value),3]])
    return result


def develop(data):
    """保留项目独立构造、剖切与排水数据，禁止自动补材料和标高。"""
    floors=data["各层"]
    for v in data["视图"].values():
        if "生成" not in v:
            continue
        kind,i=v["生成"]
        if kind=="平面":
            generated=plan(floors[i])
        elif kind=="立面":
            generated=facade(floors,i,data["女儿墙高"])
        elif kind=="梯段":
            generated=stair_section(**i)
        elif kind=="门窗表":
            generated=openings(floors)
        else:
            raise ValueError(kind)
        v["对象"]=generated+v.get("附加",[])
    return data


def stair_section(base, rise, count, step, landing, depth):
    """等跑折返梯。返回两跑截线、平台和两端支承点，厚度为竖向投影。"""
    if type(count) is not int or count<2:
        raise ValueError("每跑级数")
    for v in (rise,step,landing,depth):
        positive(v)
    mid=rise*count
    left=base+landing
    right=left+(count-1)*step
    out=[]
    for j in range(2):
        for n in range(count):
            x=right-n*step if not j else left+n*step
            z=j*mid+n*rise
            out.append(["线",[x,z],[x,z+rise]])
            if n<count-1:
                out.append(["线",[x,z+rise],[x+(-step if not j else step),z+rise]])
    out.extend([["剖",base,mid-depth,landing,depth],["线",[left,mid-depth],[right,-depth]],
                ["线",[left,mid-depth],[right,2*mid-depth]]])
    return out
