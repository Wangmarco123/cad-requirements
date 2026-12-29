import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha256
import pymupdf
from reducer95 import audit, CHECKS, angle


def fixture(digest):
    pages = []
    for i, kind in enumerate(("装配","齿轮轴","齿轮"),1):
        evidence = {key:"合成视图左上 " + key for key in CHECKS[kind]+("整页与局部",)}
        pages.append(dict(页=i,图种=kind,证据=evidence))
    pages[0].update(明细=[["1","箱座",1,"铸铁","自制"],["B1","螺栓",4,"钢","M10"]],
                    引出=["B1","1"],全表=True)
    for r,z,m in zip(pages[1:],(24,48),(48,24)):
        r["齿部"] = dict(齿数=z,配齿=m,螺旋角=[0,0,0],旋向="直",模数=2,压力角=20,
                        中心距=72,齿顶圆=2*z+4,全齿高=4.5,标准无变位全齿高=True,依据="合成设定")
    judges = [dict(代号=k,摘要=digest,评分={str(i):[[30,29,27,9],"合成样例核对第"+str(i)+"页",False]
                                             for i in range(1,4)}) for k in ("甲","乙")]
    return dict(摘要=digest,页面=pages,配对=[[2,3,"合成传动路径"]],双评=judges)


class TestReducer(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pdf = Path(tmp.name)/"drawing.pdf"
        with pymupdf.open() as doc:
            for i in range(3):
                doc.new_page().draw_circle((100,100),20)
            doc.save(self.pdf)
        self.plan = fixture(sha256(self.pdf.read_bytes()).hexdigest())

    def check(self):
        return audit(self.plan,self.pdf)["需复核"]

    def test_boundary(self):
        self.assertEqual(self.check(),[])
        self.plan["双评"][1]["评分"]["1"][0][2] = 26
        self.assertEqual(self.check(),[1])
        self.plan["双评"] = []
        self.assertEqual(self.check(),[1,2,3])

    def test_reciprocal(self):
        self.plan["页面"][2]["齿部"]["配齿"] = 48
        self.assertEqual(self.check(),[3])
        self.assertEqual(len(audit(self.plan,self.pdf)["问题"][3]),2)

    def test_helix(self):
        self.assertAlmostEqual(angle([12,30,18]),12.505)
        for r in self.plan["页面"][1:]:
            r["齿部"].update(螺旋角=[60,0,0],旋向="左",中心距=144,齿顶圆=4*r["齿部"]["齿数"]+4)
        self.assertEqual(self.check(),[2,3])
        self.plan["页面"][2]["齿部"]["旋向"]="右"
        self.assertEqual(self.check(),[])

    def test_bom(self):
        page = self.plan["页面"][0]
        page["明细"].extend([["B2","平垫",1,"钢","M10"],["B3","密封",2,"？？","自制"]])
        self.assertEqual(len(audit(self.plan,self.pdf)["问题"][1]),3)

    def test_hold(self):
        self.plan["双评"][0]["评分"]["2"][2]=True
        self.assertEqual(self.check(),[2])
        self.plan["双评"][1]["摘要"]="0"*64
        with self.assertRaises(ValueError):
            self.check()

    def test_evidence(self):
        self.plan["页面"][1]["证据"]={}
        self.assertEqual(self.check(),[2])
        self.plan["页面"].pop()
        with self.assertRaises(ValueError):
            self.check()


if __name__ == "__main__":
    unittest.main()
