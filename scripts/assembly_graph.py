"""空间表头匹配、零件指向与装配关系复核。"""
import re,math
import networkx as nx
from collections import defaultdict

TYPES={
 '通气':r'通气|呼吸|透气','液位':r'油标|油尺|油位计|油面计|油位口','排油':r'螺塞|放油|排油|油堵',
 '视孔':r'视孔|检查孔|观察孔|窥视','密封':r'密封圈|油封|毡圈|密封垫|迷宫环',
 '定位':r'定位销|圆锥销|圆柱销','紧固':r'螺钉|螺栓|螺母|垫圈','起吊':r'吊耳|吊环|吊钩|起重',
 '调整':r'调整垫|垫片|调整环','端盖':r'端盖|闷盖|透盖','支承':r'轴承','隔套':r'套筒|隔套|轴套',
 '键':r'平键|半圆键|齿轮键|花键','润滑':r'油杯|油嘴|挡油|甩油|油盘','箱体':r'箱体|箱盖|箱座|箱底',
 '传动':r'齿轮|蜗杆|蜗轮|带轮|链轮|联轴器','轴':r'轴$'}


def categories(s):
    return [k for k,p in TYPES.items() if re.search(p,s)]


def table(tokens):
    rows=[]
    for x,y,s in tokens:
        if s not in ('序号','件号'):continue
        names=[(a,b) for a,b,t in tokens if t=='名称' and a>x]
        for u,v in names:
            for w,h,t in tokens:
                if t not in ('数量','件数') or w<=u or max(abs(h-y),abs(v-y))>.12*(w-x):continue
                width=w-x
                trial=[]
                for a,b,id_ in tokens:
                    if abs(a-x)>.08*width or not re.fullmatch('[1-9][0-9]{0,3}',id_):continue
                    near=[(i,j,q) for i,j,q in tokens if abs(j-b)<.023*width]
                    label=[q for i,j,q in near if abs(i-u)<.19*width and re.search('[一-龥A-Za-z]',q)]
                    counts=[q for i,j,q in near if abs(i-w)<.07*width and q.isdecimal()]
                    if len(label)==len(counts)==1:
                        trial.append(dict(id=id_,name=label[0],qty=int(counts[0]),point=[a,b],categories=categories(label[0])))
                if len(trial)>len(rows):rows=trial
    return rows


def leader(x,y,lines):
    for a,b,c,d in lines:
        if abs(b-d)>.05 or not 2<=abs(a-c)<=35 or not min(a,c)-1<=x<=max(a,c)+1 or not 0<y-b<8:continue
        candidates=[]
        for u,v,i,j in lines:
            for p,q in [((u,v),(i,j)),((i,j),(u,v))]:
                if abs(p[1]-b)<.15 and min(a,c)-.15<=p[0]<=max(a,c)+.15 and abs(q[1]-b)>1:candidates.append(q)
        return list(candidates[0]) if len(candidates)==1 else None
    return None


def graph(tokens,lines,plan,instances=()):
    rows=table(tokens)
    ids={r['id'] for r in rows}
    issues=[];edges=[];seen=set()
    if not rows:issues.append('未定位明细表')
    if len(ids)!=len(rows):issues.append('件号重复')
    for r in rows:
        if r['qty']<1:issues.append(r['id']+' 数量无效')
        matches=[(x,y) for x,y,s in tokens if s==r['id'] and abs(x-r['point'][0])>15 and
                 not any(abs(x-p['point'][0])<145 and abs(y-p['point'][1])<2 for p in rows)]
        r['tags']=[dict(point=[x,y],tip=leader(x,y,lines)) for x,y in matches]
        if not any(t['tip'] for t in r['tags']):issues.append(r['id']+' 未定位唯一直接引线')
        for axis in rows:
            if r!=axis and axis['name'].endswith('轴') and r['name'].startswith(axis['name']):
                edges.append([axis['id'],r['id'],'名称关联候选'])
        seen.update(r['categories'])
    for item in plan.get('required',[]):
        if item not in seen:issues.append('明细表缺识别 '+item)
    G=nx.Graph()
    G.add_nodes_from(ids)
    declared=nx.DiGraph()
    for inst in instances:
        a=inst['id']
        if a not in ids:issues.append('无对应明细块 '+a)
        if inst['name'] and not any(r['id']==a and r['name']==inst['name'] for r in rows):issues.append('块名称差异 '+a)
        for key in ('parent','mate'):
            b=inst[key]
            if not b:continue
            if b not in ids or a not in ids or a==b:issues.append('块关系悬空 '+a);continue
            if key=='parent':declared.add_edge(a,b)
            edges.append([a,b,key,inst['handle']])
            G.add_edge(a,b)
    if not nx.is_directed_acyclic_graph(declared):issues.append('父级装配循环')
    if plan.get('one_instance_per_part'):
        for r in rows:
            if sum(i['id']==r['id'] for i in instances)!=r['qty']:issues.append('块数量差异 '+r['id'])
    for link in plan.get('links',[]):
        a,b=link['pair']
        if a==b or a not in ids or b not in ids or not link['source'].strip() or not link['kind'].strip():
            issues.append('未证实关系 '+str([a,b]));continue
        G.add_edge(a,b)
        edges.append([a,b,link['kind'],link['source']])
    for part in plan.get('expected',[]):
        if not any(all(row[k]==part[k] for k in ('id','qty','name')) for row in rows):
            issues.append('名称或数量不符 '+part['id'])
    if len(G) and not nx.is_connected(G):issues.append('未形成完整有据装配关系')
    if not plan.get('links'):issues.append('缺独立装配证据')
    if not plan.get('expected') or ids!={p['id'] for p in plan.get('expected',[])}:issues.append('未全量核对物料')
    return dict(rows=rows,instances=list(instances),edges=edges,components=[sorted(c) for c in nx.connected_components(G)],
                categories=sorted(seen),issues=issues)
