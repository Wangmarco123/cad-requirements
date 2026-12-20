"""Steady-state mineral processing audit. Mass t/h, assays on dry solids, %."""
import argparse
import json
import math
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(x, label, limit=1e12):
    require(type(x) in (int, float) and 0 <= x <= limit and math.isfinite(x),
            label + " 数值或单位不合法")
    return x


def indexed(rows, label):
    require(isinstance(rows, list) and rows, label+"清单为空")
    result = {}
    for row in rows:
        key = row["编号"]
        require(isinstance(key, str) and key.strip() == key and key and
                key not in result and key not in ("外入", "外出", "全厂"),
                label+"编号重复、保留或无效 "+str(key))
        result[key] = row
    return result


def reachable(start, graph):
    seen, todo = set(), [start]
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo.extend(graph.get(p, ()))
    return seen


def two_products(feed, alpha, beta, tail):
    """Single component, two dry products, no accumulation."""
    number(feed,"给矿")
    for g in (alpha,beta,tail):
        number(g,"品位",100)
    require(feed>0 and 0<=tail<alpha<beta,"需正给矿量和尾矿品位<原矿品位<精矿品位")
    ratio=(alpha-tail)/(beta-tail)
    return {"精矿量":feed*ratio,"尾矿量":feed*(1-ratio),
            "精矿产率":100*ratio,"组分回收率":100*ratio*beta/alpha}


def layout_checks(plan, nodes):
    """Screen independently measured, axis-aligned envelopes in millimetres."""
    layout=plan.get("布置mm")
    if layout is None:
        return []
    require(set(layout)=={"包络","净距"}, "布置字段不完整")
    boxes=layout["包络"]
    require(isinstance(boxes,dict) and set(boxes)==set(nodes),"作业包络未逐项对应")
    for code,box in boxes.items():
        require(isinstance(box,list) and len(box)==6 and
                all(type(v) in (float,int) and abs(v)<1e12 for v in box)
                and all(box[i]<box[i+3] for i in range(3)),code+" 三维包络无效")
    errors=[]
    require(isinstance(layout["净距"],list) and layout["净距"],"缺独立净距要求")
    for a,b,minimum in layout["净距"]:
        require(a in boxes and b in boxes and a!=b,"净距对象不符")
        number(minimum,"净距")
        u,v=boxes[a],boxes[b]
        gaps=[max(u[i]-v[i+3],v[i]-u[i+3]) for i in range(3)]
        clearance=math.hypot(*(max(0,g) for g in gaps))
        if max(gaps)<0 or clearance<minimum:
            errors.append(f"{a}/{b} 包络相交或净距不足，复核实际外形及检修空间，包络距 {clearance:g} mm")
    return errors


def audit(plan):
    require(plan["专业"] == "07" and plan["单位"] == "t/h", "专业须为07，先统一到t/h")
    elements = plan["组分"]
    require(isinstance(elements, list) and elements and
            all(isinstance(e, str) and e.strip() for e in elements)
            and len(set(elements)) == len(elements), "组分缺失或重复")
    nodes = indexed(plan["作业"], "作业")
    streams = indexed(plan["物流"], "物流")
    errors = layout_checks(plan,nodes)
    tol = plan.get("容差", {})
    limits = {"干矿":1e-6, "水":1e-6, "组分":1e-8, "百分点":1e-5, "液固比":1e-6, "矿浆量":1e-6}
    require(isinstance(tol, dict) and not set(tol)-set(limits), "未知容差")
    for k,v in tol.items():
        limits[k] = number(v, k)
    ins = {k:[] for k in [*nodes,"外出"]}
    outs = {k:[] for k in [*nodes,"外入"]}
    graph, rev, loads, stats = {}, {}, {}, {}
    for key,row in streams.items():
        a,b = row["从"],row["到"]
        require(a in outs and b in ins and a != b and (a,b)!=("外入","外出"),
                key+" 断流、自环或未知端点")
        q = number(row["干矿"],key)
        w = number(row["水"],key)
        require(q+w>0, key+" 零流量请从运行工况中移出")
        grades = row["品位"]
        require(isinstance(grades,dict) and set(grades)==set(elements),key+" 品位组分不全")
        metal = [q*number(grades[e],key+e,100)/100 for e in elements]
        require(q or not any(grades.values()),key+" 纯水流不得含干基品位")
        loads[key] = [q,w,*metal]
        stats[key] = {"矿浆量":q+w, "浓度":100*q/(q+w), "液固比":w/q if q else None,
                      "组分量":dict(zip(elements,metal))}
        for field in ("浓度","矿浆量","液固比"):
            if field in row:
                v = stats[key][field]
                if v is None or abs(number(row[field],key+field,100 if field=="浓度" else 1e12)-v)>limits[
                        {"浓度":"百分点","矿浆量":"矿浆量","液固比":"液固比"}[field]]:
                    errors.append(key+" "+field+"与复算不符")
        outs[a].append(key)
        ins[b].append(key)
        graph.setdefault(a,[]).append(b)
        rev.setdefault(b,[]).append(a)
    source, sink = outs["外入"],ins["外出"]
    require(source and sink, "缺外入或外出")
    forward,back = reachable("外入",graph),reachable("外出",rev)
    for n in nodes:
        if n not in forward & back:
            errors.append(n+" 未接通进料和最终产品")
    def total(ids):
        return [math.fsum(loads[k][i] for k in ids) for i in range(2+len(elements))]
    feed = total(source)
    require(feed[0]>0, "无外入干矿")
    for key,row in streams.items():
        q = loads[key][0]
        yield_pct = 100*q/feed[0]
        rec = {e:100*loads[key][i]/feed[i] if feed[i] else None
               for i,e in enumerate(elements,2)}
        stats[key].update(对原矿产率=yield_pct,对原矿回收率=rec)
        if "产率" in row and abs(number(row["产率"],key)-yield_pct)>limits["百分点"]:
            errors.append(key+" 对原矿产率不符")
        for e,v in row.get("回收率",{}).items():
            require(e in rec,key+" 未知组分")
            if rec[e] is None or abs(number(v,key)-rec[e])>limits["百分点"]:
                errors.append(key+" "+e+"回收率不符或分母为零")
        require(type(row.get("返回",False)) is bool,key+" 返回须为布尔值")
        if row.get("返回"):
            require(row["从"] in nodes and row["到"] in nodes and
                    row["从"] in reachable(row["到"],graph),key+" 返回流未形成闭路")
    balances = {}
    for n in [*nodes,"全厂"]:
        left,right = (source,sink) if n=="全厂" else (ins[n],outs[n])
        x,y = total(left),total(right)
        diff = [a-b for a,b in zip(x,y)]
        labels = ["干矿","水",*["组分/"+e for e in elements]]
        balances[n] = {k:[a,b,d] for k,a,b,d in zip(labels,x,y,diff)}
        for i,d in enumerate(diff):
            if abs(d)>limits[labels[i] if i<2 else "组分"]:
                errors.append(f"{n} {labels[i]}不平衡，入减出 {d:.10g} t/h")
        if n=="全厂":
            continue
        row = nodes[n]
        if "运行台数" in row:
            require(type(row["运行台数"]) is int and row["运行台数"]>0,n+" 台数无效")
        if "图例" in row:
            from mineral_blocks import SYMBOLS
            require(row["图例"] in SYMBOLS,n+" 未登记图例")
        if "单机干矿能力" in row:
            count = row["运行台数"]
            cap = number(row["单机干矿能力"],n)
            require(type(count) is int and count>0 and cap>0,n+" 台数或能力无效")
            if x[0]>count*cap+limits["干矿"]:
                errors.append(n+" 含返回的干矿负荷超过运行能力")
    for group,rowset,allowed in [
        ("作业",nodes,{"编号","图例","型号","运行台数","单机干矿能力"}),
        ("物流",streams,{"编号","从","到","干矿","水","品位","产率","浓度","液固比","矿浆量","回收率","返回"})]:
        for code,row in rowset.items():
            require(not set(row)-allowed,group+code+" 有未知字段")
    require(not set(plan)-{"专业","单位","组分","作业","物流","设计连接","必需物流","容差","布置mm"}, "计划有未知字段")
    for k in plan.get("必需物流",[]):
        if k not in streams:
            errors.append("缺少必需物流 "+k)
    for k,pair in plan.get("设计连接",{}).items():
        if k not in streams or pair != [streams[k]["从"],streams[k]["到"]]:
            errors.append(k+" 流向与设计不符")
    incomplete=[]
    if "布置mm" not in plan:
        incomplete.append("没有实测布置包络与净距，未查空间")
    if not plan.get("设计连接") or not plan.get("必需物流"):
        incomplete.append("缺独立连接或物流清单，不能证明支路完整")
    for n,row in nodes.items():
        if "单机干矿能力" not in row:
            incomplete.append(n+" 未校核处理能力")
    return {"偏差":errors,"未覆盖":incomplete,"出入表_入出差":balances,"物流复算":stats,"容差":limits}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("plan",type=Path,nargs="?")
    cli.add_argument("--two",nargs=4,type=float,metavar=("Q","ALPHA","BETA","TAIL"))
    cli.add_argument("--dxf",type=Path)
    args = cli.parse_args()
    try:
        if args.two:
            require(not args.plan and not args.dxf,"两产品反算须单独运行")
            print(json.dumps(two_products(*args.two), ensure_ascii=False,allow_nan=False))
            return 0
        require(args.plan is not None,"缺少选矿计划")
        plan = json.loads(args.plan.read_text("utf-8-sig"))
        result = audit(plan)
        if args.dxf:
            from mineral_blocks import compare
            result["偏差"].extend(compare(plan,args.dxf))
        print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
        return int(bool(result["偏差"]))
    except Exception as exc:
        print(json.dumps({"未核":str(exc)},ensure_ascii=False))
        return 2


if __name__=="__main__":
    sys.exit(main())
