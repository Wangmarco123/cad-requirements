"""生成独立的毫米合成样图及计划。不得套用示例参数。"""
import json
import sys
from pathlib import Path

import ezdxf


def sample(folder):
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    plan = dict(模式="设计", 单位="mm", 精度依据="合成测试边界", 容差=0.1,
                图区={}, 实物=[], 关联=[], 不适用={})
    for name in ("AXIS","CTRL","BASE","FINISH","LEVEL","FLOOR","HIDDEN","ELEC"):
        doc.layers.add("FX-"+name)

    for zone, offset in (("地",0), ("顶",6000)):
        def line(layer,x,y,X,Y):
            return m.add_line((x+offset,y),(X+offset,Y),dxfattribs={"layer":"FX-"+layer}).dxf.handle
        plan["图区"][zone] = dict(X=line("AXIS",-500,0,4000,0),Y=line("AXIS",0,-500,0,3000),
                                  X范围=[-500,4000],Y范围=[-500,3000],角秒容差=1,来源="合成轴网")
        if zone=="地":
            def add(kind,layer,x,**kw):
                plan["实物"].append(dict(类别=kind,编号=kind,图区=zone,图层="FX-"+layer,
                                        句柄=line(layer,x,-500,x,3000),量向="X",定位=x,来源="合成节点",**kw))
            add("主控","CTRL",500,覆盖=[-500,3000])
            add("完成面","FINISH",3025,基层=line("BASE",3000,-500,3000,3000),分层=[15,10],方向=1)
            add("排版","FLOOR",1604,板宽=800,缝宽=2,格序=2,起铺=0)
            add("隐蔽","HIDDEN",2500,管线依据="模拟管综图")
        for label,x in ([("床",1200)] if zone=="地" else [("灯",1250),("风口",1900)]):
            h = m.add_circle((offset+x,1500),50,dxfattribs={"layer":"FX-ELEC"}).dxf.handle
            plan["实物"].append(dict(类别="点位",编号=label,图区=zone,图层="FX-ELEC",句柄=h,
                                    X=x,Y=1500,安装高度依据="合成平面仅验XY",来源="模拟平面"))
    plan["图区"]["立"] = dict(X=line("AXIS",5500,0,10000,0),Y=line("AXIS",6000,-500,6000,3000),
                                X范围=[-500,4000],Y范围=[-500,3000],角秒容差=1,来源="模拟立面")
    plan["实物"].append(dict(类别="标高",编号="顶底",图区="立",图层="FX-LEVEL",量向="Y",
                            句柄=line("LEVEL",6000,2700,9500,2700),定位=2700,地坪=0,距一米线=1700,来源="模拟标高"))
    plan["关联"]=[dict(类别="投影",甲="床",乙="灯",偏X=50,偏Y=0,来源="模拟偏心"),
                  dict(类别="净距",甲="灯",乙="风口",最小中心距=650,来源="模拟包络")]
    path=folder/"demo.dxf"
    target=folder/"plan.json"
    if path.exists() or target.exists():
        raise FileExistsError("请指定新的样例目录")
    doc.saveas(path)
    target.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
    return plan,path


if __name__=="__main__":
    root=Path(sys.argv[1])
    root.mkdir(parents=True,exist_ok=True)
    sample(root)
