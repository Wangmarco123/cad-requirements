"""B01–B16 统一入口，输入为 UTF-8 JSON，所有文件均留在本机。"""
from pathlib import Path
import json,sys,subprocess,hashlib,csv,re
from civil_math import need,text,calc,quantities,price,unique

CAT={f'B{i:02}':line.split() for i,line in enumerate("""施工图会审 施工图会审 多专业会审
平立剖一致性 平立剖一致性 节点一致性
BIM属性 BIM属性 构件属性完整性
IFC数据提取 IFC数据 IFC提取
实体碰撞及净距 BIM碰撞 BIM净距
建筑工程量 建筑算量 建筑工程量
工程量清单 工程量清单 清单编制
工程造价 工程造价 材料成本
混凝土配筋 混凝土配筋 梁配筋验算
钢结构连接 钢结构连接 螺栓群
荷载组合与截面 荷载组合 截面特性
地基基础 岩土计算 地基承载力
测量复核 测量坐标 高程复核
道路与水力 道路水力 明渠过流
施工进度 CPM进度 关键路径 施工模拟
施工组织设计 施工组织设计 施工组织报告""".splitlines(),1)}
PRO={'09':'B03 B04 B05','10':'B12 B13','11':'B06 B07 B08','12':'B15 B16'}
PEERS={'model':'3d-design-requirements','animation':'animation-requirements','visual':'mechanical-visuals'}

def suggest(brief):
    return [k for k,v in CAT.items() if any(x.lower() in brief.lower() for x in v)]

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def asset(item):
    path=Path(item['path'])
    need(path.is_absolute() and path.is_file() and path.stat().st_size and sha(path)==item['sha256'],'文件变化或缺失 '+path.name)
    return path

def peer(role,params):
    root=Path(__file__).resolve().parents[2]/PEERS[role]
    if role=='visual' and not (root/'scripts/civil_visual.py').is_file():root=root/'skills'/PEERS[role]
    file=root/'scripts'/dict(model='civil_ifc.py',animation='civil_sequence.py',visual='civil_visual.py')[role]
    need(file.is_file(),'缺联查技能 '+role)
    proc=subprocess.run([sys.executable,'-B','-X','utf8',str(file)],input=json.dumps(params,allow_nan=False),capture_output=True,encoding='utf8',errors='replace',timeout=300)
    need(proc.returncode==0,role+' '+proc.stderr[-400:])
    return json.loads(proc.stdout)

def compute(plan):
    for key in ('project','revision','region'):text(plan[key])
    cases=plan['cases'];need(cases and set(cases)<=CAT.keys(),'未知或空专项')
    sources=plan['basis']
    for k in cases:
        for field in ('standard','clause','source'):text(sources[k][field])
        need(sources[k]['checked'] is True,k+' 适用性未核')
        if k in ('B06','B07','B08') and re.search(r'(50500|50854)\s*[-—]\s*2013',sources[k]['standard']):
            raise ValueError('旧版清单需单独确认过渡依据')
    out={};links=plan.get('links',{})
    need(set(links)<=PEERS.keys(),'未知联查类型')
    if set(cases)&{'B03','B04','B05'}:need('model' in links,'缺 IFC')
    for link in links.values():
        text(link['source'])
        asset(link)
        need(link['revision']==plan['revision'],'不同版附件')
    if 'model' in links:
        need('B04' in cases,'模型联查须同时记录 B04 和 IFC 版本')
        fields=cases.get('B03',{}).get('fields',[])
        pairs=cases.get('B05',{}).get('pairs',[])
        if 'B03' in cases:need(isinstance(fields,list) and fields,'缺属性清单')
        if 'B05' in cases:need(isinstance(pairs,list) and pairs,'缺碰撞对')
        volumes=[row['guid'] for row in cases.get('B06',{}).get('items',[]) if row.get('measure')=='IFC']
        info=peer('model',dict(path=links['model']['path'],fields=fields,pairs=pairs,volumes=volumes))
        ids={row['guid'] for row in info['rows']}
        if 'B03' in cases:out['B03']=dict(count=len(ids),fields=fields)
        if 'B04' in cases:
            need(info['schema']==cases['B04']['schema'],'IFC 版本不符')
            out['B04']=info
        if 'B05' in cases:out['B05']=info['checked_pairs']
    if set(cases)&{'B06','B07','B08'}:
        rows=[dict(row) for row in cases['B06']['items']]
        for row in rows:
            need(row.get('measure','手录') in ('IFC','手录'),'未知计量来源')
            if row.get('measure')=='IFC':
                need('model' in links and row['unit']=='m3' and row['count']==1 and row['deduct']==0 and not row.get('dims_m'),'IFC 实体净体积不可再次扣减或重复输入尺寸')
                row['solid_m3']=next(e['solid_m3'] for e in info['rows'] if e['guid']==row['guid'])
            else:need('solid_m3' not in row,'手录不得覆盖实体量')
        if 'model' in links:
            for row in rows:need(row['guid'] in ids,'工程量与 IFC 标识不符')
            need(len({(r['guid'],r['code']) for r in rows})==len(rows),'同构件同项重复')
        detail,bill=quantities(rows)
        out['B06']=detail
        if 'model' in links:
            for row in rows:detail[row['id']]['guid']=row['guid']
        if 'B07' in cases:
            need(set(cases['B07']['codes'])==set(bill) and len(cases['B07']['codes'])==len(bill),'清单漏项或重复')
            out['B07']=bill
        if 'B08' in cases:
            need('B07' in cases,'缺计量清单')
            need(all(v['region']==plan['region'] for v in cases['B08']['rates'].values()),'跨地区套价')
            out['B08']=price(bill,cases['B08']['rates'])
    for k,r in cases.items():
        if k not in out:out[k]=calc(k,r)
    if 'model' in links and 'B15' in out:
        mapping=links['model']['tasks']
        need(set(mapping)==set(out['B15']['schedule']),'模型与进度工序不全')
        for key,guids in mapping.items():
            need(isinstance(guids,list) and guids and set(guids)<=ids and len(guids)==len(set(guids)),'施工工序构件引用错误 '+key)
        out['model_tasks']=mapping
    if 'animation' in links:
        out['animation']=peer('animation',dict(path=links['animation']['path'],schedule=out['B15']['schedule'],events=links['animation']['events'],frames_per_day=links['animation']['frames_per_day']))
    if 'visual' in links:
        v=links['visual']
        out['visual']=peer('visual',dict(path=v['path'],legend=v['legend'],required=list(out['B15']['schedule']) if 'B15' in out else list(cases),view=v['view']))
    for item in links.values():asset(item)

    return dict(plan_sha256=digest(plan),results=out,result_sha256=digest(out),scope='单项辅助复算，未替代原图核对、签审和现场验证')

def validate(a):
    plan=a['土木计划']
    cases=set(plan['cases'])
    if '施工模拟' in a['要求']:need('animation' in plan.get('links',{}),'缺施工动画')
    if a.get('专业') in PRO:need(cases.intersection(PRO[a['专业']].split()),'缺本专业专项')
    for k in suggest(a['要求']):
        if k not in cases:text(plan.get('exclusions',{}).get(k))
    return compute(plan)

def verify(a,row,obj,mode):
    result=validate(a)
    r=row['土木复核']
    need(r['object']==obj and r['sha256']==row['摘要'] and r['plan_sha256']==result['plan_sha256'] and r['result_sha256']==result['result_sha256'],'对象、计划或结果变化')
    plan=a['土木计划']
    need(set(r['checks'])==set(plan['cases']),'专项复核不全')
    for key,check in r['checks'].items():
        for field in ('location','measured','basis'):text(check[field])
        need(check['result']=='通过','未通过 '+key)
    levels=['图纸','空间构造','工程参数','施工签审']
    need(mode in ('preview','final'),'未知用途')
    if mode=='final':
        need(plan.get('example') is not True,'示例禁止放行')
        for key,src in plan['basis'].items():
            need(re.search(r'(?:GB|CJJ|JGJ|JTG|DB|SL|CJ|CECS|T/|DL|NB|HG|地方标准).*?[0-9]',src['standard'].upper()),key+' 缺国内标准编号')
            text(src['status_source'])
            from datetime import date
            need(date.fromisoformat(src['checked_on'])<=date.today(),'核实日期超前')
    for level in levels[:2 if mode=='preview' else 4]:
        proof=r['levels'][level]
        text(proof['reviewer']);text(proof['location']);asset(proof)
        need(proof['object_sha256']==row['摘要'] and proof['plan_sha256']==result['plan_sha256'],'四级记录未绑定本版对象或计划')
        need(proof['revision']==plan['revision'] and proof['result']=='通过','缺同版分级复核 '+level)
    role={'.ifc':'model','.avi':'animation','.mp4':'animation','.mov':'animation','.mkv':'animation','.webm':'animation','.png':'visual','.jpg':'visual','.jpeg':'visual','.webp':'visual'}.get(Path(row['文件']).suffix.lower())
    if role:need(plan['links'][role]['sha256']==row['摘要'],'联查文件与交付不符')
    need(sha(row['文件'])==row['摘要'],'交付文件变化')
    return result

def export(plan,dest):
    data=compute(plan);out=data['results']
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'计算记录.json').write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False),'utf8')
    def table(name,rows):
        with (dest/(name+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f)
            for row in rows:writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])
    if 'B07' in out:
        table('工程量清单',[['编码','名称','特征','单位','工程量','金额（元）']]+[[k,v['name'],v['spec'],v['unit'],v['quantity'],out.get('B08',{}).get('amounts',{}).get(k,'')] for k,v in out['B07'].items()])
    if 'B04' in out:
        table('构件索引',[['GUID','类型','名称','楼层']]+[[v['guid'],v['type'],v['name'],v['level']] for v in out['B04']['rows']])
    if 'B15' in out:
        table('进度计划',[['工序','最早开始','最早完成','最迟开始','最迟完成','总时差']]+[[k,*[v[t] for t in ('ES','EF','LS','LF','float_days')]] for k,v in out['B15']['schedule'].items()])
    title='施工组织设计' if 'B16' in out else '建筑土木专项复算'
    lines=[plan['project']+'  '+title,plan['region']+'  '+plan['revision'],data['scope']]
    for k,v in out.items():
        if k not in CAT:continue
        b=plan['basis'][k]
        lines+=['',CAT[k][0],b['standard']+' '+b['clause']+' '+b['source']]
        if k=='B16':lines.extend(f+'  '+s for f,s in v.items())
        elif k=='B04':lines.append('构件数量 '+str(len(v['rows'])))
        else:lines.append(json.dumps(v,ensure_ascii=False,indent=2))
    (dest/'工程报告.txt').write_text('\n'.join(lines),'utf-8-sig')
    return data

if __name__=='__main__':
    plan=json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
    print(json.dumps(export(plan,Path(sys.argv[2])) if len(sys.argv)>2 else compute(plan),ensure_ascii=False))
