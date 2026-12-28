"""场景检索、结构化对账与制造程序入口。"""

import json, sys, hashlib, subprocess, csv, math
from pathlib import Path
from panel_cut import need, cut, cabinet
from fab_checks import pcb, space, factory, trace, revision, rebuild, sha
from fab_geometry import contours, dependencies, delta

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((ROOT / "references/scenes.json").read_text("utf8"))
import measure76, profiles76, native76, toolpath76
import stock77,mill78
def curve(p):return peer('model',dict(mode='curve',profile=p,sha256=digest(p)))
OPS = dict(mill=mill78.simulate,curve=curve,stock=stock77.simulate,
    profile=profiles76.assembly,loft=profiles76.loft,native=native76.run,path=toolpath76.check,
    cut=cut,
    cabinet=cabinet,
    pcb=pcb,
    space=space,
    factory=factory,
    trace=trace,
    revision=revision,
    rebuild=rebuild,
    contours=contours,
    dependencies=dependencies,
    delta=delta,
)
PEERS = dict(
    model="3d-design-requirements",
    animation="animation-requirements",
    visual="mechanical-visuals",
)


def search(q):
    q = q.strip().lower()
    need(q, "空检索")

    def score(k):
        v = INDEX[k]
        return (
            1000
            if k == q
            else max(
                [
                    len(t)
                    for t in [v["title"], *v["tags"]]
                    if len(t) > 1 and (t.lower() in q or q in t.lower())
                ]
                + [0]
            )
        )

    return {k: INDEX[k] for k in sorted(INDEX, key=score, reverse=True) if score(k)}


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def compare(key, rows):
    fields = INDEX[key]["fields"]
    seen = set()
    need(fields and rows, "无对账定义或记录")
    for r in rows:
        need(
            r["id"]
            and r["id"] not in seen
            and r["source"].strip()
            and r["target"].strip()
            and r["source"] != r["target"],
            "证据或对象",
        )
        seen.add(r["id"])
        a, b = r["expected"], r["actual"]
        need(set(a) == set(b) == set(fields), "字段不全 " + key)
        for k, x in a.items():
            y = b[k]
            need(
                type(x) == type(y)
                and type(x) in (str, float, int)
                and str(x).strip()
                and x == y,
                key + " 不一致 " + k,
            )
            if k.endswith(("错误数", "冲突数")) or k in ("自由度", "孤点数", "重线数"):
                need(x == 0, k)
            if k in ("数量", "孔数", "件数", "门数", "闭环数", "焊盘数", "实体数"):
                need(type(x) == int and x > 0, k)
            if k == "摘要" or k.endswith("摘要"):
                need(len(x) == 64 and all(c in "abcdef0123456789" for c in x), "摘要")
    return len(seen)


def peer(role, item):
    path = ROOT.parent / PEERS[role]
    if role == "visual" and not (path / "scripts/fab_peer.py").exists():
        path = path / "skills" / PEERS[role]
    f = path / "scripts/fab_peer.py"
    internal=role=='model' and item.get('mode') in ('profile','curve') and not item.get('path')
    h = digest(item['profile']) if internal else sha(item["path"])
    need(item["sha256"] == h, "关联文件已变")
    r = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(f)],
        input=json.dumps(item, allow_nan=False),
        capture_output=True,
        encoding="utf8",
        timeout=120,
    )
    need(r.returncode == 0 and (internal or sha(item["path"]) == h), role + " " + r.stderr[-250:])
    return json.loads(r.stdout)


def compute(plan):
    need(plan["revision"].strip() and plan["project"].strip(), "项目版本")
    cases = {k: compare(k, v) for k, v in plan.get("cases", {}).items()}
    measured={}
    for code,rows in plan.get('cases',{}).items():
        for row in rows:
            if "proof" in row:measured.setdefault(code,{})[row["id"]]=measure76.inspect(code,row["actual"],row["proof"])
    results = {}
    evidence = {}
    for job in plan["jobs"]:
        k = job["id"]
        op = job["op"]
        p = job["params"]
        need(k and k not in results, "重复任务")
        need(isinstance(k, str) and k.strip(), "任务编号")
        if op == "revision":
            need(p["new"] == plan["revision"], "变更版次")
        for name in (
            ["old", "new"]
            if op == "delta"
            else ["file"] if op in ("pcb", "contours", "dependencies") else []
        ):
            evidence[k + ":" + name] = sha(p[name])
        results[k] = OPS[op](p)
        for part in results[k].get('profiles',{}).values():
            part['solid']=peer('model',dict(mode='profile',profile=part,sha256=digest(part)))
    need(results or cases, "缺任务")
    linked = {}
    for link in plan.get("links", []):
        owner = results[link["job"]]
        role = link["role"]
        item = dict(link["item"])
        key = (link["job"], item["id"], role)
        need(
            item["revision"] == plan["revision"] and key not in linked,
            "重复联查或版本不符",
        )
        job=next(j for j in plan['jobs'] if j['id']==link['job'])
        if job['op']=='mill' and role=='visual':item.update(mode='voxels',projection=owner['projection'])
        if job['op']=='stock' and role=='visual':item.update(mode='height',grid=owner['grid'])
        if job['op']=='curve' and role=='model':item.update(mode='curve',profile=job['params'])
        if job['op']=='curve' and role=='animation':
            item['mode']='continuous'
            traj=json.loads(Path(item['path']).read_text('utf8'))
            need(all(t['mode'] in ('step','chain') and any(z['job']==link['job'] and z['role']=='model' and z['item']['id']==item['id'] and z['item']['sha256']==t['moving_sha256'] for z in plan['links']) for t in traj['pairs']),'运动与实体不同版')
        if "profiles" in owner:
            part=owner['profiles'][item['id']]
            if role in ('model','visual'):
                item['profile']=part
                item['mode']='profile' if role=='model' else 'mask'
            elif role=='animation':need(item['mode']=='continuous','异形件需连续轨迹')
        if "parts" in owner:
            part = next((r for r in owner["parts"] if r["id"] == item["id"]), None)
            need(part, "拆单实例不存在")
            if role == "model":
                item["size"] = part["blank"]
                item["top"] = [
                    [h["x"], h["y"], h["diameter"]]
                    for h in owner["holes"]
                    if h["id"] == item["id"]
                    and (h["face"] == "A" or h["type"] == "through")
                ]
            if role == "visual":
                item["grain"] = part["grain"]
        linked[key] = peer(role, item)
    for name, expected in plan.get("required_links", {}).items():
        for obj, roles in expected.items():
            need(roles and all((name, obj, r) in linked for r in roles), "缺联查结果")
    data = dict(
        results=results,
        comparison=cases,measured=measured,
        files=evidence,
        links=[dict(job=k[0], id=k[1], role=k[2], report=v) for k, v in linked.items()],
    )
    return dict(data, plan_sha256=digest(plan), result_sha256=digest(data))


def verify(a, row, obj, mode):
    import civil_suite as civil

    plan = a["制造计划"]
    r = row["制造复核"]
    out = compute(plan)
    need(mode in ("preview", "final") and not plan.get("example"), "用途或演示数据")
    ops = {j["op"] for j in plan["jobs"]}
    if mode=='final':
        for code,rows in plan.get('cases',{}).items():
            need(len(out['measured'].get(code,{}))==len(rows),'缺专项实测证据 '+code)
    if a.get("专业") == "13":
        need(ops & {"cut", "cabinet","profile","loft","curve"}, "缺拆单")
    if a.get("专业") == "14":
        need("pcb" in ops, "缺PCB")
        if mode=="final":need("native" in ops,"缺原生 ERC/DRC")
    need(
        r["object"] == obj
        and r["sha256"] == row["摘要"]
        and all(r[k] == out[k] for k in ("plan_sha256", "result_sha256")),
        "交付或计算发生变化",
    )
    from datetime import date

    b = plan["basis"]
    import re

    need(
        re.search(r"(GB|SJ|QB|DB|JGJ|JB|CJ|CJJ|HG|T/).*?[0-9]", b["standard"].upper())
        and b["checked"] is True
        and date.fromisoformat(b["checked_on"]) <= date.today()
        and all(
            b[k].strip()
            for k in ("standard", "clause", "source", "region", "status_source")
        ),
        "规范依据",
    )
    for level in ["图纸", "空间构造", "工程参数", "施工签审"][
        : 2 if mode == "preview" else 4
    ]:
        proof = r["levels"][level]
        civil.asset(proof)
        need(
            proof["reviewer"].strip()
            and proof["location"].strip()
            and proof["revision"] == plan["revision"]
            and proof["result"] == "通过"
            and proof["object_sha256"] == row["摘要"]
            and proof["plan_sha256"] == out["plan_sha256"]
            and proof["result_sha256"] == out["result_sha256"],
            "分级复核不符",
        )


def export(plan, path):
    out = compute(plan)
    path.mkdir(exist_ok=False)
    (path / "report.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), "utf8"
    )
    for i, r in enumerate(out["results"].values(), 1):
        if "profiles" in r:
            profiles76.export(r,path/f'profile-{i}')
        if "parts" not in r:
            continue
        from panel_dxf import write_panels

        base = path / f"job-{i}"
        base.mkdir()
        (base / "index.json").write_text(
            json.dumps(write_panels(base, r), ensure_ascii=False, indent=2), "utf8"
        )
        for k in ("parts", "holes", "hardware"):
            rows = (
                r[k]
                if k != "hardware"
                else [dict(name=a, qty=b) for a, b in r[k].items()]
            )
            if not rows:
                continue
            with (path / f"{i}-{k}.csv").open(
                "x", encoding="utf-8-sig", newline=""
            ) as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                for row in rows:
                    w.writerow(
                        {
                            k: (
                                "'" + v
                                if isinstance(v, str)
                                and v.lstrip().startswith(("=", "+", "-", "@"))
                                else v
                            )
                            for k, v in row.items()
                        }
                    )


if __name__ == "__main__":
    if sys.argv[1] == "search":
        print(json.dumps(search(sys.argv[2]), ensure_ascii=False, indent=2))
    else:
        export(json.loads(Path(sys.argv[1]).read_text("utf-8-sig")), Path(sys.argv[2]))
