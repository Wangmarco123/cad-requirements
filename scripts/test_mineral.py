"""Synthetic closed grinding circuit with two elements and recycled water."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
import ezdxf
import dispatch
import ledger
from mineral import audit, two_products
from mineral_blocks import SYMBOLS, compare, create, equipment, library, stream

EXAMPLE=Path(__file__).resolve().parents[1]/"examples/mineral.json"


class Tests(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads(EXAMPLE.read_text("utf-8-sig"))
        self.flow=self.plan["物流"]
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.path=self.folder/"drawing.dxf"

    def build(self):
        doc=create()
        m=doc.modelspace()
        for i,row in enumerate(self.plan["作业"]):
            equipment(m,row["图例"],(45*i,0),row["编号"],row["型号"],row["运行台数"])
        for i,row in enumerate(self.flow):
            stream(m,(50*i,60),row)
        doc.saveas(self.path)
        return doc

    def test_closed_circuit(self):
        result=audit(self.plan)
        self.assertFalse(result["偏差"])
        self.assertEqual(result["出入表_入出差"]["全厂"]["水"],[50,50,0])
        self.assertEqual(result["出入表_入出差"]["M1"]["干矿"],[150,150,0])
        self.assertEqual(result["物流复算"]["06"]["对原矿回收率"],{"Cu":80,"Zn":60})
        self.assertIsNone(result["物流复算"]["09"]["液固比"])

    def test_two_products(self):
        r=two_products(100,2,8,.5)
        self.assertEqual(r["精矿量"],20)
        self.assertEqual(r["组分回收率"],80)
        with self.assertRaises(ValueError):two_products(100,2,2,2)

    def test_local_water(self):
        self.flow[8]["水"]=49
        r=audit(self.plan)
        self.assertEqual(r["出入表_入出差"]["全厂"]["水"][2],0)
        self.assertEqual(len([x for x in r["偏差"] if "水不平衡" in x]),2)

    def test_dry(self):
        self.flow[7]["干矿"]=79
        self.assertIn("全厂 干矿",str(audit(self.plan)["偏差"]))

    def test_assay(self):
        self.flow[5]["品位"]["Zn"]=2
        msg=str(audit(self.plan)["偏差"])
        self.assertIn("F1 组分/Zn",msg)
        self.assertIn("全厂 组分/Zn",msg)
        self.assertNotIn("组分/Cu",msg)

    def test_claims(self):
        self.flow[5].update(产率=21,浓度=45,矿浆量=42,液固比=2,回收率={"Cu":90})
        self.assertEqual(len(audit(self.plan)["偏差"]),5)

    def test_tolerance(self):
        self.plan["容差"]={"水":0.125}
        self.flow[8]["水"]+=.125
        self.assertFalse(audit(self.plan)["偏差"])
        self.flow[8]["水"]+=.001
        self.assertTrue(audit(self.plan)["偏差"])

    def test_capacity(self):
        self.plan["作业"][0]["单机干矿能力"]=149
        self.assertIn("运行能力",str(audit(self.plan)["偏差"]))

    def test_missing_return(self):
        self.flow.pop()
        self.assertIn("缺少必需物流 09",str(audit(self.plan)["偏差"]))

    def test_reverse(self):
        self.flow[3].update(从="M1",到="C1")
        self.assertIn("04 流向",str(audit(self.plan)["偏差"]))

    def test_island(self):
        self.plan["作业"].extend([{"编号":"A"},{"编号":"B"}])
        for a,b in (("A","B"),("B","A")):
            self.flow.append(dict(self.flow[0],编号=a,从=a,到=b))
        self.assertIn("未接通",str(audit(self.plan)["偏差"]))

    def test_invalid(self):
        for field,value in [("干矿",-1),("水",float("nan")),("品位",{"Cu":1}),
                            ("到","X"),("编号","02"),("浓度",101),("返回","false")]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                audit(dict(self.plan,物流=[dict(self.flow[0],**{field:value}),*self.flow[1:]]))

    def test_space(self):
        boxes={k:[i*20,0,0,i*20+10,10,10] for i,k in enumerate(("M1","C1","F1","T1"))}
        rule=["M1","C1",10]
        self.plan["布置mm"]={"包络":boxes,"净距":[rule]}
        self.assertFalse(audit(self.plan)["偏差"])
        rule[-1]=11
        self.assertIn("净距不足",str(audit(self.plan)["偏差"]))
        boxes["C1"][0]=9
        rule[-1]=0
        self.assertTrue(audit(self.plan)["偏差"])
        boxes["C1"][0]=50
        with self.assertRaises(ValueError):audit(self.plan)

    def test_no_capacity(self):
        del self.plan["作业"][0]["单机干矿能力"]
        self.assertIn("未校核处理能力",str(audit(self.plan)["未覆盖"]))

    def test_unit(self):
        with self.assertRaises(ValueError):audit(dict(self.plan,单位="t/d"))

    def test_library(self):
        library(self.path)
        doc=ezdxf.readfile(self.path)
        self.assertFalse(doc.audit().has_errors)
        self.assertEqual(len(doc.modelspace().query("INSERT")),len(SYMBOLS))
        with self.assertRaises(FileExistsError):library(self.path)

    def test_readback(self):
        doc=self.build()
        self.assertFalse(compare(self.plan,self.path))
        m=doc.modelspace()
        m.query("INSERT")[0].get_attrib("MODEL").dxf.text="WRONG"
        m.query("INSERT")[-1].get_attrib("WATER").dxf.text="99"
        m.query("INSERT")[-2].get_attrib("TO").dxf.text="X"
        doc.saveas(self.path)
        errors=str(compare(self.plan,self.path))
        for key in ("MODEL","WATER","TO"):self.assertIn(key,errors)

    def test_hidden_and_missing(self):
        doc=self.build()
        doc.layers.get("MP_LABEL").off()
        m=doc.modelspace()
        m.delete_entity(m.query("INSERT")[0])
        doc.saveas(self.path)
        msg=str(compare(self.plan,self.path))
        self.assertIn("缺图块",msg)
        self.assertIn("不可见",msg)

    def test_dispatch(self):
        result=dispatch.run(EXAMPLE,"选矿")
        self.assertEqual(result[dispatch.CAD]["退出码"],0)
        self.flow[0]["水"]=3
        p=self.folder/"a.mineral.json"
        p.write_text(json.dumps(self.plan))
        self.assertEqual(dispatch.run(p,"")[dispatch.CAD]["退出码"],1)

    def test_gate(self):
        doc=self.build()
        root=self.folder
        req=root/"R0001.json"
        req.write_text(json.dumps({"来源":["A"],"新增":[{"来源":"A","编号":"07",
            "要求":"流程图","对象":["图"],"专业":"07","选矿计划":self.plan,"图块对照":True}],"变更":{}}))
        import hashlib
        version=hashlib.sha256(ledger.sha(req).encode()).hexdigest()
        row={"状态":"通过","位置":"模型","证据":"合成样图","文件":str(self.path)}
        def verify():
            row["摘要"]=ledger.sha(self.path)
            (root/"R0001.复核.json").write_text(json.dumps({"版本":version,"核对":{"07":{"图":row}}}))
            with contextlib.redirect_stdout(io.StringIO()):ledger.run(root,"verify")
        with self.assertRaisesRegex(ValueError,"缺选矿复核"):verify()
        row["选矿复核"]={f:"合成样例仅验证核查路径及字段" for f in ("图例依据","物流与平衡","设备与图面")}
        verify()
        doc.modelspace().query("INSERT")[0].get_attrib("COUNT").dxf.text="3"
        doc.saveas(self.path)
        with self.assertRaisesRegex(ValueError,"COUNT"):verify()


if __name__=="__main__":
    unittest.main()
