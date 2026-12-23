import json
import tempfile
import unittest
from pathlib import Path
from hashlib import sha256
from PIL import Image
from creation import verify
from machine_tool import spindle, route, calculate


class Creation(unittest.TestCase):
    def test_wall(self):
        p = dict(D=60, d=20, minWall=5, M=0, T=1, allow=50,
                 taper=[40, 10, 100, 60], slots={"a":[0, 20, 60, 5]})
        self.assertEqual(spindle(p)["wall.a"], 5)
        p["slots"]["a"][3] = 6
        self.assertRaises(ValueError, spindle, p)
        p["slots"]["a"][0] = 20
        self.assertRaises(ValueError, spindle, p)
        p["slots"]["a"] = [100, 120, 60, 12]
        self.assertEqual(spindle(p)["wall.a"], 8)

    def test_cards(self):
        p = dict(initial=[], final=["x"], steps=[["a", [], [], ["x"]], ["b", ["x"], [], []]], cards=["a","b"])
        route(p)
        p["cards"].reverse()
        self.assertRaises(ValueError, route, p)

    def test_duty(self):
        cases = json.loads((Path(__file__).resolve().parents[1]/"examples/machine_tool.json").read_text(encoding="utf8"))["机床计划"]["cases"]
        for case in cases["M02"].values():
            case["demandNm"] = {d+str(i+1):0 for d in ("forward","reverse") for i in range(case.get(d,{}).get("count",0))}
        calculate(cases)
        case["demandNm"]["forward1"] = 1e15
        self.assertRaises(ValueError, calculate, cases)
        del case["demandNm"]["forward1"]
        self.assertRaises(ValueError, calculate, cases)

    def test_capture(self):
        req = {"r":dict(对象=["a"], 过程计划={"a":["1","2"]})}
        rows = []
        review = {"r":{"a":dict(过程复核=rows)}}
        with tempfile.TemporaryDirectory() as tmp:
            for i in ("1","2"):
                data = dict(阶段=i, 软件="editor", 界面证据="title")
                for k, ext in (("截图",".png"),("阶段文件",".dxf")):
                    p = Path(tmp)/(i+ext)
                    if k == "截图":
                        im = Image.new("RGB",(4,4))
                        im.putpixel((0,0),(int(i),0,0))
                        im.save(p)
                    else:
                        p.write_text(i)
                    data[k], data[k+"摘要"] = str(p), sha256(p.read_bytes()).hexdigest()
                rows.append(data)
            verify(req,review)
            rows.reverse()
            self.assertRaises(ValueError, verify, req, review)
            rows.reverse()
            for k in ("截图","截图摘要"):
                rows[1][k] = rows[0][k]
            self.assertRaises(ValueError, verify, req, review)
            rows.pop()
            self.assertRaises(ValueError, verify, req, review)
