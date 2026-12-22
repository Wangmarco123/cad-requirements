"""Read-only geometric audits. Millimetres and degrees. No production approval."""
from pathlib import Path
import itertools
import json
import math
import sys
from collections import defaultdict


def model(path):
    import cadquery as cq
    from airframe import check_step
    check_step(path)
    parts = cq.importers.importStep(str(path)).vals()
    solids = [s for part in parts for s in part.Solids()]
    if not solids or any(not s.isValid() for s in solids):
        raise ValueError("缺少有效实体")
    return solids


def overlap(a, b):
    if not a.BoundingBox().wrapped.IsOut(b.BoundingBox().wrapped):
        return abs(a.intersect(b).Volume())
    return 0.


def solid_scan(path):
    solids = model(path)
    issues = []
    for i, s in enumerate(solids, 1):
        shells = s.Shells()
        outer = s.outerShell()
        for shell in shells:
            if not shell.isSame(outer):
                b = shell.BoundingBox()
                issues.append(f"实体{i} 封闭内腔包围尺寸 {b.xlen:.4g}×{b.ylen:.4g}×{b.zlen:.4g} mm")
        groups = defaultdict(list)
        for face in s.Faces():
            if face.geomType() != "CYLINDER":
                continue
            cyl = face._geomAdaptor().Cylinder()
            d = cyl.Axis().Direction().Coord()
            k = max(range(3), key=lambda j: abs(d[j]))
            if abs(d[k]) < .999999:
                continue
            axis = tuple(round(v, 5) for j, v in enumerate(cyl.Location().Coord()) if j != k)
            b = face.BoundingBox()
            groups[k, round(cyl.Radius(), 5)].append((axis, (b.xmin,b.ymin,b.zmin)[k],
                                                     (b.xmax,b.ymax,b.zmax)[k]))
        for (k, radius), rows in groups.items():
            pairs = set()
            for (a,x,y), (b,u,v) in itertools.combinations(rows,2):
                if min(y,v)-max(x,u) > .001 and .001 < math.dist(a,b) < radius*.5:
                    pairs.add(tuple(sorted((a,b))))
            if pairs:
                issues.append(f"实体{i} {'XYZ'[k]}向 R{radius:g} 近重合圆柱轴线 {len(pairs)} 对，复核重复孔或圆角 {sorted(pairs)}")
    for (i,a),(j,b) in itertools.combinations(enumerate(solids,1),2):
        volume = overlap(a,b)
        if volume > .001:
            issues.append(f"实体{i}/{j} 静态交叠 {volume:.5g} mm³")
    return issues


def run(plan):
    import cadquery as cq
    data = json.loads(Path(plan).read_text(encoding="utf-8-sig"))
    root = Path(plan).resolve().parent
    def group(names):
        if not names or isinstance(names,str):
            raise ValueError("需要同坐标零件文件列表")
        return cq.Compound.makeCompound([s for name in names for s in model(root/name)])
    out = []
    for case in data:
        a = group(case["moving"])
        b = group(case["fixed"])
        mode = case["mode"]
        if mode not in ("rotate","translate") or not case["samples"]:
            raise ValueError("需明确运动类型与采样位置")
        axis = cq.Vector(*case["axis"]).normalized()
        low = float(case.get("min_gap",0))
        high = float(case.get("max_gap",math.inf))
        if not 0 <= low <= high:
            raise ValueError("间隙范围无效")
        for x in case["samples"]:
            if not math.isfinite(x):
                raise ValueError("位置无效")
            if mode == "rotate":
                p = cq.Vector(*case["origin"])
                moving = a.rotate(p,p+axis,x)
            else:
                moving = a.translate(axis*x)
            gap = moving.distance(b)
            vol = overlap(moving,b) if gap < 1e-6 else 0.
            out.append(dict(对象=case["name"],位置=x,间距mm=round(gap,7),交叠mm3=round(vol,7),
                            异常=vol>.001 or not low <= gap <= high))
    if not out:
        raise ValueError("未提供检查对")
    return out


if __name__ == "__main__":
    result = run(sys.argv[1])
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(int(any(r["异常"] for r in result)))
