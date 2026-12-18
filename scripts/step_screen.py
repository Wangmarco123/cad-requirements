"""Read-only screening of a directory of STEP components in assembly coordinates."""
from pathlib import Path
import itertools
import json
import math
import sys


def screen(folder, tolerance=0.001):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID

    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("距离容差无效")
    parts = {}
    boxes = {}
    issues = []
    files = sorted(p for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() in (".stp", ".step"))
    if len(files) < 2:
        raise ValueError("需要同一装配坐标下至少两个独立零件文件")
    for f in files:
        reader = STEPControl_Reader()
        if int(reader.ReadFile(str(f))) != 1 or not reader.TransferRoots():
            raise ValueError("无法读取 " + f.name)
        s = reader.OneShape()
        if not TopExp_Explorer(s, TopAbs_SOLID).More() or not BRepCheck_Analyzer(s).IsValid():
            issues.append(f.name + " 无有效实体或拓扑异常")
        parts[f.name] = s
        b = Bnd_Box()
        BRepBndLib.Add_s(s, b)
        boxes[f.name] = b
    neighbors = {n: [] for n in parts}
    for a, b in itertools.combinations(parts, 2):
        if boxes[a].Distance(boxes[b]) > tolerance:
            continue
        dist = BRepExtrema_DistShapeShape(parts[a], parts[b])
        if not dist.IsDone():
            issues.append(f"{a} / {b} 距离未求出")
            continue
        if dist.Value() > tolerance:
            continue
        neighbors[a].append(b)
        neighbors[b].append(a)
        common = BRepAlgoAPI_Common(parts[a], parts[b])
        if not common.IsDone():
            issues.append(f"{a} / {b} 交集未求出")
            continue
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(common.Shape(), props)
        if abs(props.Mass()) > 0.001:
            issues.append(f"{a} / {b} 静态交叠 {abs(props.Mass()):.6g} mm³")
    for name, links in neighbors.items():
        if not links:
            best = math.inf
            nearest = ""
            for other in sorted(parts, key=lambda k: boxes[name].Distance(boxes[k])):
                if other == name:
                    continue
                if boxes[name].Distance(boxes[other]) > best:
                    break
                gap = BRepExtrema_DistShapeShape(parts[name], parts[other])
                if gap.IsDone() and gap.Value() < best:
                    nearest, best = other, gap.Value()
                elif not gap.IsDone():
                    issues.append(f"{name} / {other} 间隙未求出")
            issues.append(f"{name} 无邻接，最近已测 {nearest} {best:.6g} mm，复核间隙及定位")
    groups = []
    unseen = set(neighbors)
    while unseen:
        stack = [min(unseen)]
        group = []
        while stack:
            name = stack.pop()
            if name in unseen:
                unseen.remove(name)
                group.append(name)
                stack.extend(neighbors[name])
        groups.append(sorted(group))
    if len(groups) > 1:
        issues.append(f"当前阈值下分成 {len(groups)} 组，需复查运动间隙与约束")
    return {"零件文件数":len(parts), "距离容差mm":tolerance, "提示":issues,
            "邻接":neighbors, "分组":groups}


def compare_names(old, new):
    import re
    from collections import Counter
    def inventory(report):
        return Counter(re.sub(r"^(?:\d+\s+)+", "", Path(f).stem)
                       for f in report["邻接"])
    before, after = inventory(old), inventory(new)
    return {"新增或更名": sorted((after-before).elements()),
            "减少或更名": sorted((before-after).elements())}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("tolerance", type=float, nargs="?", default=0.001)
    parser.add_argument("--previous")
    args = parser.parse_args()
    try:
        report = screen(args.folder, args.tolerance)
        if args.previous:
            report["文件名变化"] = compare_names(screen(args.previous,args.tolerance), report)
            if any(report["文件名变化"].values()):
                report["提示"].append("复核更名、换件及增减依据")
    except Exception as exc:
        sys.exit("未完成 " + str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(int(bool(report["提示"])))
