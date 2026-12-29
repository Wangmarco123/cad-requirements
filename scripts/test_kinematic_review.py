import json
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from copy import deepcopy
import unittest
import pymupdf
from kinematic_review import evaluate, positions
from dispatch import run, CAD


def sample(digest):
    s = {"位形":{"工位":[{"O":[0,0],"G":[10,0],"S":[4,0],"P":[0,3]},
                         {"O":[0,0],"G":[10,0],"S":[8,0],"P":[3,0]}],
                 "固定点":["O","G"],"刚杆":[["O","P",3],["P","S",5]],"导轨":[["S","O","G"]],"误差":0.01},
         "构件":{"A":"1","B":"2","C":"2"}, "明细":[["1","曲柄",1],["2","滑块",2]],
         "输入":"A","输出":["B","C"],"传递":[["A","B","滑槽"],["A","C","滑槽"]],
         "跨视图":{"主视与剖视":["A","A"]},"中心距":[["轴距",[0,0],[30,40],50,0.1]],
         "引线":{"1":["A",[[0,0],[3,0]],[2,-1,4,1]],"2":["B",[[0,4],[3,4]],[2,3,4,5]]},
         "避让区":{"标题栏":[5,1,7,2]},
         "证据":{"运动副与支承":"A支点固定","工位与方向":"两滑块反向","视图对应":"剖面同轴",
                "尺寸依据":"模型中心坐标","线型与图框":"辅助线细于主线"}}
    return {"图纸":"sample.pdf","摘要":digest,"制图人":"丙","逐页":{"1":s},
            "双评":{who:{"摘要":digest,"逐页":{"1":[[29,29,28,9],["输入分支","支点投影","中心距","线宽"],False]}}
                    for who in ["甲","乙"]}}


class Test(unittest.TestCase):
    def test_positions(self):
        model=sample("0"*64)["逐页"]["1"]["位形"]
        self.assertEqual(positions(model),[])
        for k,msg in [("O","漂移"),("S","偏离"),("P","长度")]:
            d=deepcopy(model)
            d["工位"][1][k][1]+=1
            self.assertTrue(any(msg in item for item in positions(d)))
        del model["工位"][1]["G"]
        with self.assertRaises(ValueError):positions(model)

    def test_gate(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"sample.pdf"
            with pymupdf.open() as doc:
                doc.new_page().insert_text((60,60),"A - B / C")
                doc.save(p)
            data = sample(sha256(p.read_bytes()).hexdigest())
            f = p.with_suffix(".kinematic.json")
            f.write_text(json.dumps(data),"utf8")
            self.assertEqual(run(f,"")[CAD]["退出码"],0)
            for fail in ("低分","保留","漏支路","数量","中心距","穿字","错位","跨视图","交叉"):
                d = deepcopy(data)
                s = d["逐页"]["1"]
                a = d["双评"]["甲"]["逐页"]["1"]
                if fail=="低分":a[0][0]-=1
                if fail=="保留":a[2]=True
                if fail=="漏支路":s["传递"].pop()
                if fail=="数量":s["明细"][1][2]=1
                if fail=="中心距":s["中心距"][0][2][0]=0
                if fail=="穿字":s["避让区"]["字"]=[1,-1,2,1]
                if fail=="错位":s["引线"]["1"][1][-1]=[1,0]
                if fail=="跨视图":s["跨视图"]["主视与剖视"][1]="B"
                if fail=="交叉":
                    s["引线"]["1"][1][0]=[0,4]
                    s["引线"]["2"][1][0]=[0,0]
                self.assertEqual(evaluate(d,p)["整改页"],["1"],fail)
            for fail in ("混版","漏页","自评","错指","非数","漏评"):
                d=deepcopy(data)
                if fail=="混版":d["双评"]["甲"]["摘要"]="0"*64
                if fail=="漏页":d["逐页"].clear()
                if fail=="自评":d["制图人"]="甲"
                if fail=="错指":d["逐页"]["1"]["引线"]["1"][0]="C"
                if fail=="非数":d["逐页"]["1"]["中心距"][0][1][0]=float("nan")
                if fail=="漏评":d["双评"].pop("甲")
                with self.assertRaises(ValueError):evaluate(d,p)


if __name__=="__main__":
    unittest.main()
