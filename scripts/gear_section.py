"""平行轴减速器剖面复测。读取模型空间中与轴平行的成对轮廓。"""
from math import isfinite
from reducer95 import value, need, clean


def section(doc, jobs):
    need(doc.units==4,"需毫米模型")
    space = doc.modelspace()
    errors, readings = [], {}
    need(isinstance(jobs, list) and jobs, "缺剖面检查对象")
    for job in jobs:
        name = job["名称"]
        need(clean(name) and name not in readings, "名称无效或重复")
        axis = job["轴向"]
        need(axis in ("x","y"), "仅支持水平或竖直轴")
        i = int(axis=="y")
        def line(handle):
            e = doc.entitydb.get(handle)
            need(e is not None and e.dxftype()=="LINE" and e.dxf.owner==space.layout_key,
                 "缺模型空间直线")
            a,b = e.dxf.start, e.dxf.end
            need(all(isfinite(x) for x in (*a,*b)) and abs(a.z)+abs(b.z)<1e-7,
                 "仅支持二维轮廓")
            return a,b

        def pair(handles):
            edges=[]
            for h in handles:
                a,b=line(h)
                need(abs(a[1-i]-b[1-i])<1e-7 and abs(a[i]-b[i])>1e-7,"轴向边无效")
                edges.append((a[1-i],min(a[i],b[i]),max(a[i],b[i])))
            (x,l,r),(y,u,v)=sorted(edges)
            need(y>x and abs(l-u)+abs(r-v)<1e-6,"轮廓两侧端点不齐")
            return (x+y)/2,y-x,l,r

        def issue(test, why):
            if not test:
                errors.append(name+" "+why)

        out=readings[name]={}
        if job["类型"]=="支承":
            x,d,l,r=pair(job["轴颈"])
            y,b,u,v=pair(job["内圈孔"])
            required=value(job["要求搭接"])
            need(0<required<=v-u+1e-7,"搭接依据超出内圈宽度")
            overlap=max(0,min(r,v)-max(l,u))
            out.update(实际搭接=overlap,内圈宽=v-u,轴颈直径=d,孔径=b)
            issue(abs(x-y)+abs(d-b)<1e-6,"轴颈偏心或孔径不符")
            issue(overlap+1e-7>=required,"未插入或搭接不足")
        else:
            need(job["类型"]=="齿轮","未识别类型")
            x,d,l,r=pair(job["齿顶"])
            need(job["内壁"] and value(job["最小净距"])>0,"缺内壁或正净距依据")
            gaps=[]
            for h in job["内壁"]:
                a,b=line(h)
                need(abs(a[1-i]-b[1-i])<1e-7 and min(a[i],b[i])<=l and max(a[i],b[i])>=r,
                     "所选直壁未覆盖全齿宽，另核端壁或斜面")
                gaps.append(abs(x-a[1-i])-d/2)
            out.update(齿顶直径=d,齿宽=r-l,净距=min(gaps))
            issue(min(gaps)+1e-8>=job["最小净距"],"齿顶与内壁重合、干涉或余量不足")
            need(job["结构"] in ("整体","分体"),"须明确结构")
            if job["结构"]=="整体":
                for key in ("齿部键","独立轮毂孔","孔轴配合","独立齿轮件号","齿部键明细"):
                    need(type(job[key]) is bool,"缺齿部局部核对结果")
                    issue(not job[key],"整体齿轮轴残留"+key)
                for side,edge in zip(("左段","右段"),(l,r)):
                    y,b,u,v=pair(job[side])
                    issue(abs(x-y)<1e-6 and abs((v if side=="左段" else u)-edge)<1e-6,
                          side+"偏心或未与齿部衔接")
    return {"实测":readings,"问题":errors}
