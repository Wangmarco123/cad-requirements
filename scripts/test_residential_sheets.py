"""小型住宅合成图。仅验证制图接口，尺寸不作设计依据。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
import ezdxf
from housing import insert_node
from residential_sheets import compile_set
from residential_views import wall, openings


def floor(i):
    front=[[900,"C1",1800,1500,900],[5000,"C2",2000,1500,900],[9100,"C1",1800,1500,900]]
    back=[[900,"C1",1800,1500,900],[9000,"C1",1800,1500,900]]
    if i==0:
        back.append([5400,"M1",1200,2200,0])
    else:
        back.append([5400,"C3",1200,1200,1100])
    for hole in front+back:
        hole[0]+=100
    walls=[[[-100,0,12100,0],200,front],[[-100,8000,12100,8000],200,back],
           [[0,100,0,7900],200,[[2200,"C3",1200,1200,1100]]],
           [[12000,100,12000,7900],200,[[2200,"C3",1200,1200,1100]]]]
    for x in (4200,7800):
        walls.append([[x,100,x,7900],160,[[2700,"M2",900,2100,0],[4400,"M2",900,2100,0]]])
    for x in (100,7880):
        walls.append([[x,4000,x+4020,4000],160,[]])
    extra=[["尺寸",[0,0],[12000,0],-1250],["尺寸",[0,0],[0,8000],850],
           ["尺寸",[0,0],[0,4000],450],["尺寸",[0,4000],[0,8000],450]]
    for a,b in ((0,4200),(4200,7800),(7800,12000)):
        extra.append(["尺寸",[a,0],[b,0],-650])
    for k in range(10):
        extra.append(["线",[4700,1300+k*270],[7300,1300+k*270]])
    extra.extend([["框",4700,1300,2600,2430],["线",[6000,1300],[6000,3730]],
                  ["线",[5300,3500],[5300,850],[6650,850],[6650,3500]],
                  ["线",[6500,3250],[6650,3500],[6800,3250]],
                  ["字",[5950,4150],"上" if not i else "下",3],
                  ["字",[6000,5950],"±0.000" if not i else "+3.200",3]])
    for x,label in zip((0,4200,7800,12000),"1234"):
        extra.extend([["圆",[x,-1880],270],["字",[x,-1880],label,3],["线",[x,-1610],[x,-1310]]])
    for y,label in zip((0,4000,8000),"ABC"):
        extra.extend([["圆",[-1500,y],270],["字",[-1500,y],label,3],["线",[-1230,y],[-910,y]]])
    extra.extend([["线",[5100,-150],[5100,-380],[5300,-380]],["字",[5500,-310],"1",2.5],
                  ["线",[5100,8200],[5100,8800],[5300,8800]],["字",[5500,8800],"1",3]])
    return {"层高":3200,"反向墙":[5],"门号反侧":[4,5],"墙":walls,"房间":[[[2000,1950],"起居室" if not i else "卧室"],
            [[9850,1950],"餐厅" if not i else "卧室"],[[2050,6000],"卫生间"],
            [[9900,6000],"厨房" if not i else "书房"]],"补图":extra}


def demo():
    views={}
    pages=[]
    def page(name,items):
        number=len(pages)+1
        pages.append({"图号":"S"+str(number),"纸张":[594,420],"项目":"小型住宅建筑制图",
                      "标题":name,"图名":[t for t,k,v in items],
                      "净区":[[10,220,285,190],[299,220,285,190],[10,28,285,190],[299,28,285,190]]})
        for title,k,content in items:
            key="生成" if isinstance(content[0],str) else "对象"
            views[title]={"原点":[len(views)*50000,0],"比例":k,key:content}
    page("平面与立面", [("首层平面",75,["平面",0]),("二层平面",75,["平面",1]),
                   ("南立面",75,["立面",0]),("北立面",75,["立面",1])])
    roof=[["墙",0,0,12000,8000],["框",200,200,11600,7600],["线",[200,4000],[11800,4000]],
          ["尺寸",[0,0],[12000,0],-800],["尺寸",[0,0],[0,8000],800]]
    for x in (1500,6000,10500):
        for y,s in ((600,1),(7400,-1)):
            roof.extend([["线",[x,y+2800*s],[x,y]],["线",[x-130,y+s*300],[x,y],[x+130,y+s*300]],
                         ["字",[x+500,y+1400*s],"2%",3]])
    for x in (400,11600):
        for y in (350,7650):
            roof.append(["圆",[x,y],100])
    page("屋面与门窗", [("屋面排水",75,roof),("西立面",50,["立面",2]),
                       ("东立面",50,["立面",3]),("门窗表",1,["门窗表",0])])
    section=[]
    for z in (0,3200,6400):
        if z==3200:
            section.append(["剖",3730,z-120,4170,120])
        else:
            section.append(["剖",100,z-120,7800,120])
        section.extend([["字",[9500,z],f"{z/1000:.3f}",3],
                        ["线",[8000,z],[8700,z]]])
    section.extend([["剖",-100,-120,200,7120],["剖",7900,2200,200,2100],
                    ["剖",7900,5500,200,1500],["框",7900,0,200,2200],
                    ["框",7900,4300,200,1200],["线",[0,-120],[8500,-120]]])
    for z in (0,3200):
        section.append(["尺寸",[0,z],[0,z+3200],600])
    from residential_views import stair_section
    stair=stair_section(100,160,10,270,1200,120)
    section.extend(stair)
    stair.extend([["剖",3730,3080,1300,120],["剖",3730,-120,1300,120],
                  ["尺寸",[1300,0],[3730,0],-340],["尺寸",[5250,0],[5250,3200],-450],
                  ["字",[550,1770],"1.600",3],["字",[4300,3370],"3.200",3]])
    page("楼梯与构造", [("1-1 楼梯间剖面",50,section),("梯段剖面",25,stair),
        ("踏步节点",5,[["节点","梯步",[270,160,60],[0,0],0],["尺寸",[0,160],[270,160],400],["尺寸",[0,0],[0,160],80]]),
        ("女儿墙节点",10,[["节点","女儿墙",[1300,600,200],[0,0],0],
                     ["尺寸",[0,0],[0,600],210],["尺寸",[0,600],[200,600],230],["线",[120,640],[420,810],[960,810]],["字",[740,870],"压顶",3]])])
    page("局部构造",[(n,k,[["节点",n,values,[0,0],0],["尺寸",[0,0],[values[0],0],-k*12],["尺寸",[0,0],[0,values[1]],k*14]])
                      for n,k,values in [("窗台",10,[200,900,50]),("平开门",10,[900,160,35]),
                                         ("地漏",10,[1200,1200,60]),("阳台栏杆",10,[1800,1100,60])]])
    def room(kitchen):
        a=4020
        b=3820
        marks=[["墙",0,0,a,120],["墙",0,b-120,a,120],
               ["尺寸",[0,0],[a,0],-380],["尺寸",[0,0],[0,b],390]]
        # 卫生间在西侧，厨房在东侧，入口靠内廊。
        side=0 if kitchen else a-120
        marks.extend([["墙",side,120,120,200],["墙",side,1220,120,2480],
                      ["墙",a-120-side,120,120,3580],
                      ["节点","平开门",[900,120,28],[0,1220] if kitchen else [a,320],-90 if kitchen else 90]])
        if kitchen:
            marks.extend([["框",3300,120,600,3580],["框",120,3100,3180,600],
                          ["框",1450,3180,860,440],["圆",[3550,2000],150],
                          ["圆",[3550,2450],150],["框",120,2300,750,800],
                          ["字",[530,2700],"冰箱",3],["字",[1870,2860],"洗涤",3],
                          ["字",[3000,2180],"灶台",3]])
        else:
            marks.extend([["框",120,2400,1400,1300],["线",[120,2400],[1520,3700]],
                          ["圆",[450,3400],55],["框",120,120,600,1400],["圆",[420,780],220],
                          ["框",2040,3400,650,300],["圆",[2360,3080],310],
                          ["字",[1830,1950],"卫生间",3],["字",[950,2700],"淋浴",3]])
        return marks
    notes=[["字",[0,62-j*12],s,3] for j,s in enumerate([
        "建筑共两层，层高均为 3.200 m，屋面板顶标高 6.400 m。",
        "平面尺寸按毫米标注，楼层标高采用米。",
        "首层及二层轴网见 S1，门窗洞口与数量见 S2。",
        "屋面向南北两侧找坡，坡向及水落口位置见 S2。",
        "楼梯每层二十级，每跑十级，踏面宽 270，踢面高 160。",
        "卫生间与厨房设备定位分别见本张左右两图。"])]
    finishes=[]
    for i,row in enumerate([["部位","地面","墙面","顶棚"],["起居室","地砖","涂料","涂料"],
                            ["卧室","木地板","涂料","涂料"],["厨房","地砖","墙砖","吊顶"],
                            ["卫生间","防滑地砖","墙砖","吊顶"]]):
        for j,val in enumerate(row):
            finishes.extend([["框",j*36,-i*14,36,14],["字",[j*36+18,7-i*14],val,3]])
    page("设备布置与说明",[("卫生间大样",30,room(False)),("首层厨房大样",30,room(True)),
                       ("建筑说明",1,notes),("装修表",1,finishes)])
    pages[2]["必见文字"]=["0.000","3.200","6.400","压顶"]
    pages[4]["必见文字"]=[r[2] for r in notes]
    return {"各层":[floor(0),floor(1)],"女儿墙高":600,"图纸":pages,"视图":views}


class TestSheets(unittest.TestCase):
    def test_native_entities(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"home.dxf"
            log=compile_set(demo(),path)
            self.assertEqual(sum(map(len,log.values())),20)
            m=ezdxf.readfile(path).modelspace()
            for kind in ("DIMENSION","HATCH","INSERT"):
                self.assertGreater(len(m.query(kind)),0)

    def test_bind(self):
        from residential_sheets import bind_existing, verify_sheets
        with tempfile.TemporaryDirectory() as root:
            src=Path(root)/"source.dxf"
            out=Path(root)/"placed.dxf"
            d=ezdxf.new("R2010",units=4)
            e=d.modelspace().add_circle((5000,6000),500)
            d.saveas(src)
            page=demo()["图纸"][0]
            page.update(图名=["节点"],比例={"节点":[2,10,20]})
            data={"句柄组":{"节点":[e.dxf.handle]},"图纸":[page]}
            log=bind_existing(src,data,out)
            h,k,x,y=log["S1"]["节点"]
            self.assertEqual(k,10)
            read=ezdxf.readfile(out)
            v=read.entitydb[h]
            v.dxf.view_center_point=(x+5,y)
            with self.assertRaises(ValueError):
                verify_sheets(read,log)
            v.dxf.view_center_point=(x,y)
            v.dxf.view_height*=2
            with self.assertRaises(ValueError):
                verify_sheets(read,log)
            data["句柄组"]["节点"]=[]
            with self.assertRaises(ValueError):
                bind_existing(src,data,Path(root)/"bad.dxf")

    def test_print_and_stair(self):
        from residential_plot import commands
        from residential_views import stair_section
        self.assertEqual(commands(["S1","S2"]).count("_.-PLOT"),2)
        with self.assertRaises(ValueError):
            commands(["S1\n_other"])
        run=stair_section(10,150,9,300,1200,100)
        self.assertEqual(run[-1][-1],[3610,2600])
        with self.assertRaises(ValueError):
            stair_section(10,150,0,300,1200,100)

    def test_clip(self):
        import pymupdf
        from residential_plot import inspect_pdf
        with tempfile.TemporaryDirectory() as root:
            spec={"图号":"S1","纸张":[594,420],"净区":[[10,28,285,190]],"图名":["SECTION"],
                  "必见文字":["6.400"]}
            scale=72/25.4
            doc=pymupdf.open()
            page=doc.new_page(width=594*scale,height=420*scale)
            page.insert_text((100,387*scale),"SECTION",fontsize=8)
            page.insert_text((100,300*scale),"6.40")
            doc.save(Path(root)/"S1.pdf")
            doc.close()
            with self.assertRaisesRegex(ValueError,"打印文字不完整"):
                inspect_pdf(root,spec)
            spec["必见文字"]=["6.40"]
            self.assertEqual(inspect_pdf(root,spec),["SECTION"])

    def test_node(self):
        m=ezdxf.new().modelspace()
        a,b,c=[insert_node(m,"窗台",[x,900,50],(x,1),90) for x in (200,200,300)]
        self.assertEqual(a.dxf.name,b.dxf.name)
        self.assertNotEqual(a.dxf.name,c.dxf.name)

    def test_reject(self):
        with self.assertRaises(ValueError):
            wall([0,0,300,0],200,[[10,"M1",900,2000,0]])
        f=floor(0)
        f["墙"][0][2][0][2]=1900
        with self.assertRaises(ValueError):
            openings([f])
        with tempfile.TemporaryDirectory() as tmp:
            d=demo()
            d["视图"]["首层平面"]["比例"]=1
            with self.assertRaises(ValueError):
                compile_set(d,Path(tmp)/"bad.dxf")


if __name__=="__main__":
    if sys.argv[1:]==["--sample"]:
        print(json.dumps(demo(),ensure_ascii=False,indent=2))
    else:
        unittest.main()
