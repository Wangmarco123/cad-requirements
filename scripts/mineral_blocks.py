"""Original editable schematic blocks, not facsimiles of a standards publication."""
import argparse
from pathlib import Path
import ezdxf

# Each symbol uses a local drawing grid. Lines, circles and arcs stay editable.
SYMBOLS = {
    "JAW":("颚式破碎机",["-8,6 -3,-6 -1,-6 -5,6 -8,6","7,6 3,-6 1,-6 4,6 7,6"]),
    "CONE":("圆锥破碎机",["-9,5 -6,-5 6,-5 9,5","-5,-4 0,5 5,-4 -5,-4","0,-4 0,-7"]),
    "SCREEN":("振动筛",["-9,4 8,0 8,-3 -9,1 -9,4","-6,1 -6,-3 -8,-5","5,-3 5,-6"]),
    "BALL":("球磨机",["-8,5 8,5 8,-5 -8,-5 -8,5","-10,1 -8,1","8,-1 10,-1"],[(-4,-2,1.6),(0,-2,1.6),(4,-2,1.6),(-2,1,1.6)]),
    "ROD":("棒磨机",["-8,5 8,5 8,-5 -8,-5 -8,5","-6,2 6,2","-6,0 6,0","-6,-2 6,-2"]),
    "SPIRAL":("螺旋分级机",["-9,0 8,5 8,1 -9,-4 -9,0","-7,-3 -6,1 -3,-2 -2,2 1,-1 2,3 5,0 6,4"]),
    "CYCLONE":("水力旋流器",["-5,5 5,5 5,1 1,-6 -1,-6 -5,1 -5,5","-9,4 -5,4","0,7 0,2"]),
    "FLOAT":("浮选机",["-9,4 -8,-5 8,-5 9,4","-8,2 8,2","0,7 0,-2","-4,-2 4,-2"],[(-5,0,0.8),(4,0,1),(6,4,0.7)]),
    "MAG":("磁选机",["-9,0 -6,-5 6,-5 9,0","-3,4 -3,0 3,0 3,4"],[(0,1,5)]),
    "THICK":("浓密机",["-10,4 -10,-1 0,-5 10,-1 10,4","-10,3 10,3","0,6 0,-5 0,-7","-7,0 0,-3 7,0"]),
    "FILTER":("圆盘过滤机",["-9,0 -9,-5 9,-5 9,0","-10,1 10,1"],[(-5,1,3.5),(0,1,3.5),(5,1,3.5)]),
    "PUMP":("渣浆泵",["-10,0 -5,0","0,5 9,5 9,3 4,3","-2,2 3,0 -2,-2 -2,2"],[(0,0,5)]),
    "BELT":("带式输送机",["-7,2 7,2","-7,-2 7,-2"],[(-7,0,2),(7,0,2)]),
    "BIN":("矿仓",["-7,6 -7,0 -1,-5 -1,-7","7,6 7,0 1,-5 1,-7","-7,5 7,5"]),
    "MIX":("搅拌槽",["-6,5 -6,-5 6,-5 6,5","0,7 0,-3","-4,-4 4,-2","-4,-2 4,-4"]),
    "TABLE":("摇床",["-8,5 8,5 6,-5 -8,-2 -8,5","-6,3 6,3","-6,1 4,1","-6,-1 2,-1"]),
}
PREFIX="MP07_"


def create():
    doc=ezdxf.new("R2010",setup=True)
    doc.styles.add("MP_CN",font="simsun.ttc")
    for layer,color in [("MP_EQUIP",5),("MP_LABEL",7),("MP_FLOW",3)]:
        doc.layers.add(layer,color=color)
    for code,spec in SYMBOLS.items():
        block=doc.blocks.new(PREFIX+code)
        for line in spec[1]:
            block.add_lwpolyline([tuple(map(float,p.split(","))) for p in line.split()])
        for x,y,r in spec[2] if len(spec)>2 else ():
            block.add_circle((x,y),r)
        for tag,pos in [("ID",(-13,-10)),("NAME",(-13,-13)),
                        ("MODEL",(-13,-16)),("COUNT",(5,-10))]:
            block.add_attdef(tag,pos,height=2,dxfattribs={"style":"MP_CN","layer":"MP_LABEL"})
    flow=doc.blocks.new(PREFIX+"STREAM")
    flow.add_line((-6,0),(6,0))
    flow.add_lwpolyline([(3,1.5),(6,0),(3,-1.5)])
    for i,tag in enumerate(("ID","FROM","TO","DRY","WATER","GRADE")):
        flow.add_attdef(tag,(-7,3+3*i),height=2,dxfattribs={"style":"MP_CN","layer":"MP_LABEL"})
    return doc


def equipment(space,code,pos,identifier,model,count):
    ref=space.add_blockref(PREFIX+code,pos,dxfattribs={"layer":"MP_EQUIP"})
    ref.add_auto_attribs({"ID":identifier,"NAME":SYMBOLS[code][0],
                          "MODEL":model,"COUNT":str(count)})
    return ref


def stream(space,pos,row):
    ref=space.add_blockref(PREFIX+"STREAM",pos,dxfattribs={"layer":"MP_FLOW"})
    ref.add_auto_attribs({"ID":row["编号"],"FROM":row["从"],"TO":row["到"],
                          "DRY":str(row["干矿"]),"WATER":str(row["水"]),
                          "GRADE":" ".join(f"{k}={v}" for k,v in row["品位"].items())})
    return ref


def compare(plan,path):
    doc=ezdxf.readfile(path)
    errors=[]
    expected={}
    for row in plan["作业"]:
        expected["E",row["编号"]]=(row["图例"],{"MODEL":row["型号"],
            "COUNT":str(row["运行台数"]),"NAME":SYMBOLS[row["图例"]][0]})
    for row in plan["物流"]:
        expected["F",row["编号"]]=("STREAM",{"FROM":row["从"],"TO":row["到"],
            "DRY":row["干矿"],"WATER":row["水"],"GRADE":row["品位"]})
    seen=set()
    for ref in doc.modelspace().query("INSERT"):
        if not ref.dxf.name.startswith(PREFIX):
            continue
        code=ref.dxf.name[len(PREFIX):]
        attrs={a.dxf.tag:a.dxf.text for a in ref.attribs}
        key=("F" if code=="STREAM" else "E",attrs.get("ID",""))
        label=" ".join(key)
        for e in [ref,*ref.attribs]:
            layer=doc.layers.get(e.dxf.layer)
            if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.invisible or (
                    e.dxftype()=="ATTRIB" and e.is_invisible):
                errors.append(label+" 图块或属性可能不可见")
                break
        if key not in expected or key in seen or len(attrs)!=len(ref.attribs):
            errors.append(label+" 未登记、重复编号或重复属性")
            continue
        seen.add(key)
        kind,fields=expected[key]
        if code!=kind:
            errors.append(label+" 图例不符")
        for tag,want in fields.items():
            actual=attrs.get(tag,"")
            try:
                if tag in ("DRY","WATER"):
                    actual=float(actual)
                if tag=="GRADE":
                    pairs=[v.split("=") for v in actual.split()]
                    actual={k:float(v) for k,v in pairs}
                    if len(actual)!=len(pairs):
                        raise ValueError
            except ValueError:
                actual=None
            if actual!=want:
                errors.append(label+" "+tag+" 与清单不符")
    return errors+["缺图块 "+" ".join(k) for k in sorted(expected.keys()-seen)]


def library(path):
    if Path(path).exists():
        raise FileExistsError(path)
    doc=create()
    m=doc.modelspace()
    for i,code in enumerate(SYMBOLS):
        equipment(m,code,(i%4*42,-(i//4)*32),code,"",1)
    doc.saveas(path)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.output.suffix.lower()!=".dxf":
        parser.error("另存为新 DXF")
    library(args.output)
