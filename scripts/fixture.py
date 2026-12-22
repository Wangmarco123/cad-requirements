"""受限定工况的机加工与夹具初筛。单位 mm、N、min。"""
import hashlib
import json
import math
import sys
from decimal import Decimal
from pathlib import Path


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def numbers(values, low=0):
    for x in values:
        require(type(x) in (int, float) and math.isfinite(x) and x >= low, f"数值越界 {x}")
    return values


def positive(*values):
    require(all(x > 0 for x in numbers(values)), "参数须为正")


def rank(contacts):
    """每个无摩擦点接触只限制一个法向速度，转动列按特征长度归一。"""
    rows = []
    for point, normal in contacts:
        x, y, z = numbers(point, -math.inf)
        a, b, c = numbers(normal, -math.inf)
        require(abs(math.hypot(a,b,c)-1) < 1e-7, "定位法向须为单位向量")
        rows.append([a,b,c,y*c-z*b,z*a-x*c,x*b-y*a])
    scale = max([1]+[abs(v) for row in rows for v in row[3:]])
    for row in rows:
        row[3:] = [v/scale for v in row[3:]]
    i = 0
    for col in range(6):
        if i == len(rows):
            break
        j = max(range(i,len(rows)), key=lambda k: abs(rows[k][col]))
        if abs(rows[j][col]) <= 1e-8:
            continue
        rows[i], rows[j] = rows[j], rows[i]
        pivot = rows[i]
        for k in range(i+1,len(rows)):
            f = rows[k][col]/pivot[col]
            rows[k] = [u-f*v for u,v in zip(rows[k],pivot)]
        i += 1
    return i


def calculate(p):
    out = {}
    for key in ("毛坯","路线","切削","定位","夹紧","元件","夹具体","刀路","装配"):
        require(str(p["依据"].get(key) or "").strip(), "缺依据 "+key)
    q,m,a,b,count = p["生产"]
    positive(q,m,count)
    require(all(type(x) is int for x in (q,m,count)) and max(numbers([a,b])) < 100, "生产纲领")
    n = math.ceil(Decimal(q*m)*(100+Decimal(str(a)))*(100+Decimal(str(b)))/10000)
    out.update(年件数=n,毛坯数=(n+count-1)//count)
    stock,part,allow,kerf,ends = numbers(p["联坯长度"])
    positive(part,stock)
    require(count == 1 or kerf > 0, "漏切缝")
    out["长度余量"] = stock-count*(part+2*allow)-(count-1)*kerf-ends
    require(out["长度余量"] >= -1e-8, "联坯长度不足")
    state = set(p["初态"])
    ids = set()
    for op,uses,remove,add in p["路线"]:
        require(op and op not in ids and set(uses+remove)<=state, f"缺基准或重复工序 {op}")
        if op == p["装夹工序"]:
            require(uses and set(p["定位面"]) and set(p["定位面"])<=set(uses), "定位面未登记")
        ids.add(op)
        state = (state-set(remove))|set(add)
    require(p["装夹工序"] in ids and set(p["终态"]) == state, "工序状态")
    contacts = p["定位点"]
    target = p["要求秩"]
    r = rank(contacts)
    require(type(target) is int and 1<=target<=6 and r==target, f"约束秩 {r} 与要求不符")
    require(len(contacts)==r, "冗余约束须复核")
    out["秩"] = r
    e1,e2,span,x,datum,other,tol = p["误差"]
    numbers([e1,e2,datum,other])
    numbers([x],-math.inf)
    positive(span,tol)
    out["误差上界"] = abs(1-x/span)*e1+abs(x/span)*e2+datum+other
    require(out["误差上界"] <= tol+1e-10, "超工序误差限")
    kc,area,d,rpm,feed,z,eff,kw = p["切削"]
    positive(d,rpm,feed,z,eff,kw)
    require(type(z) is int and eff<=1, "齿数或效率")
    mode = p.get("加工方式","铣削")
    require(mode in ("铣削","钻削","车削","镗削"),"未知切削模型")
    require(mode=="铣削" or z==1,"非铣削进给按每转填，倍率取1")
    if mode=="钻削":
        torque,axial = p["钻削实测"]
        positive(torque,axial)
        force = torque*2000/d
        power = torque*math.pi*rpm/30000/eff
        out["轴向力"] = axial
    else:
        positive(kc,area)
        force = kc*area
        torque = force*d/2000
        power = force*math.pi*d*rpm/60000000/eff
    out.update(切向力=force,扭矩=torque,输入功率=power,分钟进给=feed*z*rpm)
    require(power<=kw, "功率不足")
    h,v,height,arm,lever,mu,k,available,limit = numbers(p["夹紧"])
    positive(lever,mu,k,available,limit)
    require(mu<=1 and k>=1 and h>=force, "水平设计载荷、摩擦或安全系数")
    if mode=="钻削":
        require(v>=axial,"漏轴向力")
    if "螺旋压板" in p:
        moment,pitch,eta,drive,resist,derate = p["螺旋压板"]
        positive(moment,pitch,eta,drive,resist,derate)
        require(eta<=1 and derate<=1,"效率或折减错误")
        out["理论压紧力"] = 2000*math.pi*moment*eta/pitch*drive/resist*derate
        require(available<=out["理论压紧力"]<=limit,"压板能力或上限")
    slip = k*(v+h/mu)
    tip = k*(h*height+v*arm)/lever
    out.update(防滑=slip,防倾覆=tip,所需夹紧力=max(slip,tip))
    require(max(slip,tip)<=available<=limit,"夹紧不足或超限")
    for name,rated,load in p["元件"]:
        positive(rated,load)
        require(name and rated>=load,"元件超载 "+name)
    require(p["元件"],"缺元件")
    for name,length,stack,depth,min_eng,gap in p["盲孔"]:
        positive(length,stack,depth,min_eng,gap)
        require(min_eng<=length-stack<=depth-gap, "旋入或顶底 "+name)
    for key in ("壁厚","孔边距","行程","刀具净距","装卸净距"):
        actual,minimum = p[key]
        positive(actual,minimum)
        require(actual>=minimum, key+"不足")
    require(p["明细"] and p["明细"]==p["装配实例"] and
            all(type(i) is int and i>0 for i in p["明细"].values()),"件号数量不一致")
    require(all(math.isfinite(v) for v in out.values()),"计算溢出")
    return out


def file_digest(file):
    digest = hashlib.sha256()
    for chunk in iter(lambda: file.read(1048576),b""):
        digest.update(chunk)
    return digest.hexdigest()


def compare_model(plan):
    ref = plan["三维联查"]
    for key in ("模型","报告"):
        path = Path(ref[key])
        require(path.is_absolute(),key+"须为绝对路径")
        with path.open("rb") as file:
            require(file_digest(file)==ref[key+"摘要"],key+"已改变")
    report = json.loads(Path(ref["报告"]).read_text(encoding="utf-8-sig"))
    require(report["sha256"]==ref["模型摘要"] and report["criteria"]==ref["条件摘要"],
            "三维条件或模型版本不符")
    require(not report["issues"],"三维提示未处理")
    groups = {"刀具净距":{"进刀","切削","退刀"},"装卸净距":{"装入","取出"}}
    values = report["夹具净距"]
    for name,phases in groups.items():
        hits = {k:v[0] for k,v in values.items() if k.split("/")[0] in phases}
        require({k.split("/")[0] for k in hits}==phases,"路径缺项 "+name)
        numbers(hits.values())
        require(abs(min(hits.values())-plan[name][0])<=1e-6,name+"与包络报告不符")


def verify(plan, rows):
    result = calculate(plan)
    if "三维联查" in plan:
        compare_model(plan)
    require(set(plan["联查"])==set(rows) and rows,"联查对象不齐")
    seen = set()
    for obj,row in rows.items():
        fields = plan["联查"][obj]
        require(fields,"缺联查字段")
        for field in fields:
            value,place = row["夹具复核"][field]
            expected = result[field] if field in result else plan["共享"][field]
            if isinstance(expected,str):
                ok = value==expected and bool(expected.strip())
            else:
                numbers([value,expected],-math.inf)
                ok = abs(value-expected)<=1e-6
            require(ok and isinstance(place,str) and place.strip(),obj+" "+field+" 回读不符")
            seen.add(field)
    require(set(result)<=seen,"计算结果未全部复核")


if __name__=="__main__":
    print(json.dumps(calculate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))),
                     ensure_ascii=False,allow_nan=False))
