"""Evidence-based reducer review. Inputs are transcribed observations, not OCR."""
from hashlib import sha256
from math import cos, radians, isfinite
from pathlib import Path
import json
import re
import pymupdf
from architect_review import panel_gate

CHECKS = {
    "装配": ("投影与轴线", "剖切及定位", "润滑与密封", "明细与件号"),
    "轴": ("轴段尺寸链", "键槽断面", "基准及公差", "材料与热处理"),
    "齿轮轴": ("轴段尺寸链", "键槽断面", "齿部及基准", "材料与热处理"),
    "齿轮": ("轮缘轮毂剖切", "孔系与键槽", "齿部及基准", "材料与热处理")
}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def value(x):
    need(type(x) in (int, float) and isfinite(x), "缺有限数值")
    return x


def angle(dms):
    d, m, s = map(value, dms)
    need(int(d) == d and int(m) == m and 0 <= d < 90 and 0 <= m < 60 and 0 <= s < 60, "螺旋角度分秒")
    return d + m/60 + s/3600


def clean(x):
    return isinstance(x, str) and x.strip() and not re.search(r"[?？]|待填|待定|占位", x)


def audit(plan, pdf):
    digest = sha256(Path(pdf).read_bytes()).hexdigest()
    need(plan["摘要"] == digest, "错版取证")
    rows = plan["页面"]
    with pymupdf.open(pdf) as doc:
        need(len(rows) == len(doc) > 0, "漏页")
        forms = ["文字可提取" if p.get_text().strip() else "不可提取，须看渲染及局部" for p in doc]
    pages = {r["页"]:r for r in rows}
    need(set(pages) == set(range(1,len(rows)+1)) and all(type(i) is int for i in pages), "页码")
    issues = {i:[] for i in pages}
    gears, results = {}, []
    for i, row in pages.items():
        kind = row["图种"]
        for key in CHECKS[kind] + ("整页与局部",):
            if not clean(row.get("证据", {}).get(key)):
                issues[i].append("未核 " + key)
        if kind == "装配":
            ids, specs = set(), {}
            for n, name, qty, mat, spec in row["明细"]:
                need(clean(n) and clean(name) and type(qty) is int and qty > 0, "明细行")
                n = n.strip().upper()
                if n in ids:
                    issues[i].append("重复件号 " + n)
                ids.add(n)
                if not clean(mat) or not clean(spec):
                    issues[i].append("材料或规格缺证 " + n)
                elif any(c.isdigit() for c in spec):
                    specs.setdefault("".join(spec.split()).upper(), set()).add(name.strip())
            for spec, names in specs.items():
                if len(names) > 1:
                    issues[i].append("异名同规格需核 " + spec + " " + "、".join(sorted(names)))
            leads = row["引出"]
            need(all(clean(n) for n in leads), "件号格式")
            delta = ids ^ {n.strip().upper() for n in leads}
            if not ids or delta or row.get("全表") is not True:
                issues[i].append("明细或引出未闭合 " + ",".join(sorted(delta)))
        if kind in ("齿轮","齿轮轴"):
            g = row["齿部"]
            for k in ("齿数","配齿"):
                need(type(g[k]) is int and g[k] > 0, "齿数须正整数")
            beta = angle(g["螺旋角"])
            need(g["旋向"] in (("左","右") if beta else ("直",)), "旋向")
            need(all(value(g[k]) > 0 for k in ("模数","压力角","中心距","齿顶圆","全齿高")), "正尺寸")
            need(g["压力角"] < 90, "压力角")
            if g.get("标准无变位全齿高") is not True or not clean(g.get("依据")):
                issues[i].append("缺标准无变位全齿高依据，停用简式")
            else:
                m = g["模数"]
                d = m*g["齿数"]/cos(radians(beta))
                aa = m*(g["齿数"]+g["配齿"])/(2*cos(radians(beta)))
                results.append(dict(页=i,分度圆=d,齿顶圆=d+2*m,按本页配齿中心距=aa))
                for k, v in (("中心距",aa),("齿顶圆",d+2*m),("全齿高",2.25*m)):
                    if abs(v-g[k]) > .0050001:
                        issues[i].append(k+"与本页齿部不符")
            gears[i] = g
    linked = set()
    for a,b,source in plan["配对"]:
        need(a in gears and b in gears and a != b and clean(source), "配对页或依据")
        x,y = gears[a],gears[b]
        linked.update((a,b))
        for i,j in ((a,b),(b,a)):
            if gears[i]["配齿"] != gears[j]["齿数"]:
                issues[i].append(f"配齿与第{j}页齿数不符")
        if all(g.get("标准无变位全齿高") is True and clean(g.get("依据")) for g in (x,y)):
            pair_center = sum(g["模数"]*g["齿数"]/cos(radians(angle(g["螺旋角"]))) for g in (x,y))/2
            results.append(dict(配对页=[a,b],按两页实齿中心距=pair_center))
            for i in (a,b):
                if abs(pair_center-gears[i]["中心距"]) > .0050001:
                    issues[i].append("按两页实齿复算中心距不符")
        for key in ("模数","压力角","中心距","螺旋角","旋向"):
            mismatch = x[key] != y[key]
            if key == "旋向":
                mismatch = (x[key],y[key]) not in (("左","右"),("右","左"),("直","直"))
            if mismatch:
                for i in (a,b):
                    issues[i].append(f"{a}/{b}页 {key}不匹配")
    for i in gears.keys()-linked:
        issues[i].append("缺配对页，需补配轮独立依据")
    scores = {}
    pending = list(pages)
    if plan.get("双评"):
        panel = {}
        for judge in plan["双评"]:
            name = judge["代号"]
            need(clean(name) and name not in panel, "评审身份")
            panel[name] = (judge["摘要"],judge["评分"])
        scores, wait = panel_gate(digest, list(map(str,pages)), [30,30,30,10], panel)
        pending = list(map(int,wait))
    return dict(摘要=digest,页面状态=forms,复算=results,问题=issues,逐页分数=scores,
                需复核=sorted(set(pending)|{i for i in issues if issues[i]}))


def run(path):
    plan = json.loads(Path(path).read_text("utf-8-sig"))
    return audit(plan, Path(path).parent/plan["图纸"])
