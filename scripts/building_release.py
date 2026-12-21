"""18 checks. Recompute numeric checks, require independent signed-off observations."""
from pathlib import Path
import json
import re
from hashlib import sha256
from building_model import analyze
from building_native import verify_values

ITEMS={f'BIM{i:02}':s for i,s in enumerate(
    '源图 代理 图框 轴网 标高 分区 基础 墙柱 梁 板 墙体 门窗 楼梯坡道 屋面 立面 碰撞 反投影 原生交付'.split(),1)}
CORE=set('BIM01 BIM04 BIM05 BIM06 BIM16 BIM17 BIM18'.split())


def required(req):
    t=req.get('要求','').upper()
    return ('建筑三维计划' in req or 'BIM' in t and re.search('建筑|土建|房建',t)
            or (re.search('建筑|土建|房建|办公楼|教学楼|住宅|楼房|厂房|梁板柱|楼层|地下室',t)
                or str(req.get('专业')) in ('02','03')) and re.search('三维建模|三维模型|建筑三维|3D建模|转三维|建筑3D|BIM',t))


def check(ok,msg):
    if not ok:
        raise ValueError('建筑三维 '+msg)


def meaningful(v):
    return isinstance(v,str) and len(v.strip())>=4 and not re.search('未核|待定|待确认|占位|未通过|TODO',v,re.I)


def bound(row):
    p=Path(row['文件'])
    check(p.is_absolute() and p.is_file() and p.stat().st_size>0 and
          sha256(p.read_bytes()).hexdigest()==row['摘要'],'证据版本不符')
    return p


def verify(plan,review,digest,derived=False):
    check(isinstance(plan,dict) and isinstance(review,dict),'缺计划或复核')
    check(review.get('摘要')==digest,'模型摘要不符')
    check(plan.get('源图') and meaningful(plan.get('范围')),'缺范围或源图')
    native_digest=digest
    if derived:
        bound(review["原模型"])
        native_digest=review["原模型"]["摘要"]
        check(native_digest!=digest and meaningful(review.get("出图对照")),"衍生图缺原模型对照")
    for src in plan['源图']:
        bound(src)
        if "扫描" in src:
            scan=json.loads(bound(src["扫描"]).read_text("utf-8-sig"))
            if "转换图" in src:
                bound(src["转换图"])
            check(scan["source"]==src.get("转换图",src)["摘要"],"扫描与回读底图不符")
            if scan["counts"].get("ACAD_PROXY_ENTITY",0):
                check(plan["专项"]["BIM02"]=="适用" and
                      review.get("代理未定位")==[] and meaningful(review.get("代理复核")),
                      "代理对象未定位或未排除")
            if scan.get("external"):
                check(meaningful(review.get("外参复核")),"外部参照未确认")
        else:
            check(meaningful(src.get("替代检查")),"缺扫描或替代检查")
    scope=plan['专项']
    rows=review['专项']
    check(set(scope)==set(rows)==set(ITEMS),'必须覆盖18项')
    for key,title in ITEMS.items():
        row=rows[key]
        if scope[key]!='适用':
            check(key not in CORE and meaningful(scope[key]) and row.get('状态')=='不适用'
                  and row.get('依据')==scope[key],key+' 排除缺依据')
            continue
        check(row.get('状态')=='通过' and all(meaningful(row.get(k)) for k in ('位置','依据','实测')),
              key+' '+title+' 缺实查')
        bound(row['证据'])
    for key in ('原软件重开','试改','人工图面','未覆盖处置'):
        check(meaningful(review.get(key)),key)
    check(review.get('未决')==[],'仍有未决')
    model=json.loads(bound(plan['几何']).read_text('utf-8-sig'))
    report=analyze(model)
    check(not report['differences'] and not report['unsupported'],'反投影或支承偏差')
    contact=review.get('交叠处置',{})
    pairs={a+'|'+b for a,b,v in report['collisions']}
    check(set(contact)==pairs and all(meaningful(v) for v in contact.values()),'交叠未分类')
    axes={(v['id'],v['axis']) for v in model['views']}
    expected=report['volumes']
    check(all((i,'z') in axes and ((i,'x') in axes or (i,'y') in axes) for i in expected),
          '缺逐件平面和竖剖')
    measured=json.loads(bound(review['原生回读']).read_text('utf-8-sig'))
    extra=plan.get("原生专项构件",{})
    manual=review.get("原生专项构件",{})
    check(set(extra)==set(manual) and not set(extra).intersection(expected),"专项构件错漏")
    check(set(plan["构件清单"])==set(expected).union(extra) and
          len(plan["构件清单"])==len(expected)+len(extra),"构件清单未逐件覆盖")
    for name,basis in extra.items():
        item=manual[name]
        check(meaningful(basis) and item["摘要"]==native_digest and item["状态"]=="通过"
              and all(meaningful(item.get(k)) for k in ("几何","平立剖","碰撞","属性")),
              name+" 异形构件未核")
        bound(item["证据"])
    check(measured['摘要']==native_digest and set(measured['体积'])==set(expected),'原生对象不一致')
    verify_values(model,measured["体积"],measured["截面"])
    return report
