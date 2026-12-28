import unittest, tempfile, copy, json
from pathlib import Path
import fusion as f
import ezdxf


def example():
    row = dict(
        face="A",
        origin="RB",
        axis="v",
        u=31,
        v=41,
        count=2,
        pitch=32,
        diameter=6,
        depth=8,
        type="blind",
        edge=5,
        source="合成孔型",
    )
    spec = dict(material="合成材料", bands=[1] * 4, grain="u", hardware={}, drills=[])
    p = dict(
        body=[800, 1200, 450, 18, 6],
        doors=2,
        door_t=18,
        gap=2,
        usable=[1220, 2440],
        kerf=3,
        spec={k: copy.deepcopy(spec) for k in ["side", "deck", "door", "back"]},
    )
    p["spec"]["side"].update(drills=[row], hardware={"合成连接件": 2})
    return dict(
        project="DEMO",
        example=True,
        revision="R1",
        jobs=[dict(id="sample", op="cabinet", params=p)],
    )


def drawing(path, kind="normal"):
    d = ezdxf.new(units=4)
    m = d.modelspace()
    m.add_lwpolyline([(0, 0), (80, 0), (80, 50), (0, 50)], close=kind != "open")
    m.add_circle((10, 10), 3)
    if kind == "double":
        m.add_line((0, 0), (80, 0))
    if kind == "change":
        m.add_circle((50, 20), 2)
    if kind == "cross":
        m.add_circle((1, 25), 3)
    d.saveas(path)


class Manufacturing(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.plan = example()
        self.p = self.plan["jobs"][0]["params"]

    def test_catalog(self):
        self.assertEqual(len(f.INDEX), 200)
        self.assertEqual(sum(bool(v["fields"]) for v in f.INDEX.values()), 76)
        for k in f.INDEX:
            self.assertIn(k, f.search(k))

    def test_cut(self):
        r = f.cabinet(self.p)
        self.assertEqual(
            [len(r["parts"]), len(r["holes"]), sum(r["hardware"].values())], [7, 4, 4]
        )
        self.assertEqual(r["parts"][2]["blank"], [762, 448, 18])
        self.assertEqual(r["parts"][-1]["blank"], [395, 1194, 18])
        self.assertEqual(
            [(x["x"], x["y"]) for x in r["holes"][:2]], [(418, 40), (418, 72)]
        )
        f.export(self.plan, self.root / "run")
        with self.assertRaises(FileExistsError):
            f.export(self.plan, self.root / "run")

    def test_dxf_tamper(self):
        from panel_dxf import verify_panel

        f.export(self.plan, self.root / "cut")
        path = self.root / "cut/job-1/panel-0001.dxf"
        d = ezdxf.readfile(path)
        d.modelspace().query("CIRCLE")[0].dxf.layer = "PROFILE"
        d.saveas(path)
        r = f.cabinet(self.p)
        with self.assertRaises(ValueError):
            verify_panel(path, r["parts"][0], r["holes"][:2])

    def test_review(self):
        a = {"专业": "13", "制造计划": self.plan}
        with self.assertRaises(ValueError):
            f.verify(a, {"制造复核": {}}, "A", "final")
        self.plan.pop("example")
        self.plan["basis"] = dict(
            standard="GB/T 3324-2024",
            clause="demo",
            region="demo",
            source="demo",
            status_source="demo",
            checked=True,
            checked_on="2025-12-01",
        )
        out = f.compute(self.plan)
        file = self.root / "proof"
        file.write_text("demo")
        r = dict(
            object="A",
            sha256="a" * 64,
            plan_sha256=out["plan_sha256"],
            result_sha256=out["result_sha256"],
            levels={},
        )
        row = {"制造复核": r, "摘要": r["sha256"]}
        for level in ["图纸", "空间构造", "工程参数", "施工签审"]:
            r["levels"][level] = dict(
                reviewer="demo",
                location="demo",
                path=str(file),
                sha256=f.sha(file),
                object_sha256=r["sha256"],
                revision="R1",
                plan_sha256=r["plan_sha256"],
                result_sha256=r["result_sha256"],
                result="通过",
            )
        f.verify(a, row, "A", "final")
        del r["levels"]["施工签审"]
        with self.assertRaises((ValueError, KeyError)):
            f.verify(a, row, "A", "final")

    def test_drills(self):
        row = self.p["spec"]["side"]["drills"][0]
        for k, v in [("u", 4), ("pitch", 3), ("depth", 18), ("face", "")]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                p = copy.deepcopy(self.p)
                p["spec"]["side"]["drills"][0][k] = v
                f.cabinet(p)
        self.p["spec"]["side"]["drills"].append(dict(row, face="B", depth=10))
        with self.assertRaises(ValueError):
            f.cabinet(self.p)

    def test_file(self):
        a = self.root / "a.dxf"
        b = self.root / "b.dxf"
        drawing(a)
        params = dict(file=str(a), sag=0.01, layers={"0": "cut"})
        self.assertEqual(f.contours(params)["inner"], 1)
        drawing(b)
        self.assertFalse(f.delta(dict(old=a, new=b))["added"])
        drawing(b, "change")
        self.assertEqual(len(f.delta(dict(old=a, new=b))["added"]), 1)
        f.dependencies(dict(file=a, root=self.root, required={}))
        with self.assertRaises(ValueError):
            f.dependencies(dict(file=a, root=self.root, required={"A": ["ID"]}))
        for bad in ("open", "double", "cross"):
            drawing(a, bad)
            with self.assertRaises(ValueError):
                f.contours(params)

    def test_pcb(self):
        a = self.root / "a.dxf"
        drawing(a)
        r = self.root / "report"
        r.write_text(
            json.dumps(
                dict(
                    source="demo",
                    kicad_version="test",
                    sheets=[dict(violations=[])],
                    violations=[],
                    unconnected_items=[],
                    schematic_parity=[],
                )
            )
        )
        g = self.root / "G"
        g.write_text("%FSLAX46Y46*%\n%MOMM*%\nM02*")
        p = dict(
            file=a,
            sag=0.01,
            layers={"0": "cut"},
            edge=2,
            tolerance=0.01,
            mounts=[[10, 10, 6]],
            erc=r,
            drc=r,
            erc_source="demo",
            drc_source="demo",
            components=[dict(ref="R1", footprint="R", bom="R", xy=[30, 20], side="F")],
            gerber={"F": g},
        )
        f.pcb(p)
        p["mounts"][0][0] = 20
        with self.assertRaises(ValueError):
            f.pcb(p)

    def test_room(self):
        p = dict(
            bottom=2500,
            top=2700,
            limit=2800,
            floor=0,
            clearance=2450,
            level="2",
            opening_level="2",
            system="A",
            opening_system="A",
            pipe=[[0, 80], [0, 80]],
            opening=[[0, 100], [0, 100]],
            allowance=10,
        )
        f.space(p)
        p["opening_level"] = "1"
        with self.assertRaises(ValueError):
            f.space(p)

    def test_factory(self):
        p = dict(
            tags=["A"],
            pid=["A"],
            anchors=[[0, 0], [10, 10]],
            foundation=[[10, 10], [0, 0]],
            tolerance=0.01,
            aisle=2000,
            load=1700,
            side=100,
        )
        f.factory(p)
        p["load"] = 1900
        with self.assertRaises(ValueError):
            f.factory(p)

    def test_trace(self):
        p = dict(
            values=[
                dict(value=4, drawing=4, unit="mm", location="P1", source="客户确认")
            ]
        )
        f.trace(p)
        p["values"][0]["source"] = "OCR"
        with self.assertRaises(ValueError):
            f.trace(p)

    def test_revision(self):
        a = self.root / "a"
        a.write_text("a")
        p = dict(
            new="2",
            old="1",
            current={"a": a},
            previous={"a": "0" * 64},
            approved=["a"],
            previews={
                "a": dict(file=a, sha256=f.sha(a), revision="2", source=f.sha(a))
            },
        )
        f.revision(p)
        a.write_text("b")
        with self.assertRaises(ValueError):
            f.revision(p)
        m = dict(actual=2, revision="2", unit="mm", file=a)
        q = dict(
            old="1",
            new="2",
            required=["model", "drawing"],
            dof=0,
            errors=0,
            parameters=dict(
                x=dict(
                    target=2, unit="mm", tol=0, measurements=dict(model=m, drawing=m)
                )
            ),
        )
        f.rebuild(q)
        m["actual"] = 1
        with self.assertRaises(ValueError):
            f.rebuild(q)


def case(k, fields):
    def check(self):
        a = {
            name: (
                "a" * 64
                if name.endswith("摘要")
                else (
                    0
                    if name.endswith(("错误数", "冲突数"))
                    or name in ("孤点数", "重线数", "自由度")
                    else 1
                )
            )
            for name in fields
        }
        r = dict(id="demo", source="a", target="b", expected=a, actual=a.copy())
        f.compare(k, [r])
        for name in fields:
            with self.assertRaises(ValueError):
                f.compare(k, [dict(r, actual=dict(a, **{name: "changed"}))])

    return check


for k, v in f.INDEX.items():
    if v["fields"]:
        setattr(Manufacturing, "test_scene_" + k, case(k, v["fields"]))
if __name__ == "__main__":
    unittest.main()
