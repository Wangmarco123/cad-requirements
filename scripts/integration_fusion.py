"""四技能同版样例。"""

from test_fusion import *


def run():
    import cadquery as cq
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plan = example()
        key = "side-1"
        step = root / "part.step"
        shape = (
            cq.Workplane("XY")
            .box(448, 1198, 18, centered=False)
            .faces(">Z")
            .workplane()
            .pushPoints([(418, 40), (418, 72)])
            .hole(6, 8)
        )
        cq.exporters.export(shape, str(step))
        png = root / "image.png"
        im = Image.new("RGB", (10, 10))
        im.putdata([(100 + 20 * (i // 10 % 2),) * 3 for i in range(100)])
        im.save(png)
        path = root / "track.json"
        boxes = [[x, 0, 0, x + 448, 1198, 18] for x in [0, 10, 20]]
        path.write_text(
            json.dumps(
                dict(
                    revision="R1",
                    frames=[dict(frame=i, id=key, box=b) for i, b in enumerate(boxes)],
                )
            )
        )

        def link(role, path, **kw):
            return dict(
                role=role,
                job="sample",
                item=dict(
                    id=key, path=str(path), sha256=f.sha(path), revision="R1", **kw
                ),
            )

        plan["links"] = [
            link("model", step, tolerance=0.01),
            link(
                "animation",
                path,
                obstacles=[[480, 0, 0, 500, 100, 20]],
                clearance=10,
                start=boxes[0],
                end=boxes[-1],
                count=3,
            ),
            link("visual", png, rgb=[110] * 3, tolerance=2, roi=[0, 0, 10, 10]),
        ]
        plan["required_links"] = {"sample": {key: list(f.PEERS)}}
        r = f.compute(plan)
        if len(r["links"]) != 3:
            raise AssertionError()
        for i, field, value in [
            (0, "sha256", "bad"),
            (1, "clearance", 13),
            (2, "rgb", [255] * 3),
        ]:
            p = copy.deepcopy(plan)
            p["links"][i]["item"][field] = value
            p["links"].insert(0, p["links"].pop(i))
            try:
                f.compute(p)
            except ValueError:
                continue
            raise AssertionError(field)
        print("STEP + track + image OK", r["links"])


if __name__ == "__main__":
    run()
