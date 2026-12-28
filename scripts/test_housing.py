"""仅使用合成坐标。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import ezdxf
from housing import audit, build, combine, layout


def rect(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def sample():
    unit = {"户型":[["A","甲"]],"房间":[["A","起居","L",rect(100,100,5000,4000)],
           ["A","卧室","B",rect(100,4300,3000,4000)]],"电梯":[rect(3500,4500,1600,1600)]}
    floors = []
    for i in range(2):
        z = 3200*i
        floors.append(dict(combine(unit,2,6000),层=str(i+1)+"层",标高=z,层高=3200,
            外框=rect(0,0,12000,9000),承重轴=[0,6000,12000],级数=20,步宽=260,
            分跑=[[10,2340,z+1600],[10,2340,z+3200]],
            平面洞口=[["W1",2000,1400]],立面洞口=[["W1",2000,1400]]))
    return dict(任务=dict(层数=2,单元数=2,层高=3200,每层井数=2,户型={"甲":["起居","卧室"]},
                净面积={"起居":[18,23],"卧室":[10,14]},必画=["平面","剖面"]),
        楼层=floors,剖面标高=[0,3200,6400],总说明=dict(建筑面积=216,使用面积=128,
        使用系数=59.26,户数=4,户均建筑面积=54),汇水区=["甲区"],雨水管=["管"],
        排水={"甲区":"口","口":"管"},高程={"甲区":90,"口":20,"管":0},
        净区={"S1":[[20,60,500,300]]},目录=["平面","剖面","节点"],
        视图=[["平面","S1",12000,9000,100,12],["剖面","S1",9000,6400,50,10],
             ["节点","S1",900,800,10,10]],
        节点=dict(女儿墙=[900,800,150],梯步=[260,160,60],窗台=[250,700,45],
                 地漏=[900,950,50],平开门=[850,220,40],阳台栏杆=[1400,1150,70]))


class Housing(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"out"
            self.assertEqual(build(sample(),path),[])
            doc = ezdxf.readfile(path/"住宅草图.dxf")
            self.assertEqual(len(doc.modelspace().query("INSERT")),6)
            self.assertEqual(len(doc.layouts.get("S1").query("LWPOLYLINE")),3)
            self.assertEqual(len(doc.modelspace().query('LWPOLYLINE[layer=="HOME-ROOM"]')),8)
            self.assertEqual(sample()["楼层"][0]["房间"][2][3][0],[11900,100])
            with self.assertRaises(FileExistsError):
                build(sample(),path)

    def test_edit_and_route(self):
        import dispatch
        from housing import verify_plan
        with tempfile.TemporaryDirectory() as tmp:
            d = sample()
            source = Path(tmp)/"x.housing.json"
            source.write_text(json.dumps(d),"utf8")
            self.assertEqual(dispatch.run(source,"")[dispatch.CAD]["退出码"],0)
            out = Path(tmp)/"new"
            build(d,out)
            path = out/"住宅草图.dxf"
            doc = ezdxf.readfile(path)
            doc.modelspace().query('LWPOLYLINE[layer=="HOME-LIFT"]').first.translate(5,0,0)
            doc.saveas(path)
            self.assertIn("错位",str(verify_plan(d,path)))
            d["楼层"][0]["电梯"] = []
            source.write_text(json.dumps(d),"utf8")
            self.assertEqual(dispatch.run(source,"")[dispatch.CAD]["退出码"],1)

    def test_faults(self):
        for key,value,msg in [("电梯",[],"电梯"),("立面洞口",[],"洞口"),("承重轴",[0],"承重"),
                              ("标高",3100,"标高"),("分跑",[[9,2340,4800]],"投影"),
                              ("房间",[],"缺房间"),("单元",["1"],"单元")]:
            with self.subTest(key=key):
                d = sample()
                d["楼层"][1][key] = value
                self.assertIn(msg,str(audit(d)[1]))
        d = sample()
        d["楼层"][0]["房间"][0][3] = rect(200,200,5000,5000)
        d["总说明"]["使用系数"] = 59.25
        d["剖面标高"].pop()
        d["排水"]["口"] = "甲区"
        for msg in ("重叠","井道冲突","使用系数","剖面标高","循环","无正坡"):
            self.assertIn(msg,str(audit(d)[1]))
        d = sample()
        d["总说明"]["使用系数"] = 59.25
        self.assertEqual(audit(d)[1],["使用系数应为59.26"])

    def test_layout(self):
        for key,value in [("目录",["平面"]),("净区",{"S1":[[0,0,5,5]]}),("净区",{})]:
            with self.assertRaises(ValueError):
                layout(dict(sample(),**{key:value}),ezdxf.new())


if __name__ == "__main__":
    if sys.argv[1:] == ["--sample"]:
        print(json.dumps(sample(),ensure_ascii=False,indent=2))
    else:
        unittest.main()
