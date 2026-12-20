"""工程专项台账与三维、动画交叉核查。只接受项目给定的限值。"""
import argparse, hashlib, json, math, subprocess, sys, tempfile
from pathlib import Path
from specialties import CAT, LEVELS, suggest

PEERS={'三维':'3d-design-requirements','动画':'animation-requirements'}
EXT={'三维':{'.step','.stp','.obj','.stl','.glb','.ply'},'动画':{'.avi','.mov','.mp4','.mkv','.webm','.m4v'}}
STAGES={'图纸':1,'结构':2,'工程':3,'制造':4}
EXTRA={
 'E01':['材料状态','设备与上下模','轧制方向','试折批次'],
 'E02':['配合部位','配合与温升依据'],
 'E03':['失效状态','制动负载谱'],
 'E04':['绳索规格与破断试验','载人及监管判定','误触发与回弹隔离'],
 'E05':['母材和焊材','焊接工艺评定','疲劳载荷谱'],
 'E06':['车型及市场','整车版本与变更'],
 'E07':['载荷组合','轴荷分配依据'],
 'E08':['行程边界','轮胎与悬架状态'],
 'E09':['车辆类别','水电气适用性及消防'],
 'E10':['连接型式及额定值','主挂匹配'],
 'E11':['牵引许可与额定值','防脱及联动'],
 'E12':['姿态及时间基','连续碰撞与实车对照']}
SPECIAL={'E01':['板厚mm','内半径mm','转角度','外边合计mm','展开实测mm','逐弯BDmm'],
         'E02':['孔下限mm','孔上限mm','轴下限mm','轴上限mm','允许最小间隙mm','允许最大间隙mm']}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def text(v,n=2):
    return isinstance(v,str) and len(v.strip())>=n and not any(t in v for t in ('待确认','待填写','未验证','未核实','未通过','不通过','无依据','尚未','TODO')) and v.strip() not in ('通过','不适用','无','待定','待确认','未核','示例','暂无','N/A','TODO','待填写','未验证')
def number(v):
    return type(v) in (float,int) and math.isfinite(v)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def artifact(item):
    require(isinstance(item,dict) and text(item.get('文件')),'缺证据文件')
    p=Path(item['文件'])
    require(p.is_absolute() and p.is_file() and p.stat().st_size and sha(p)==item.get('摘要'),'证据文件缺失或已变化 '+p.name)
    return p
def empty_file():return {'文件':'','摘要':''}

def checks(code,level):
    return CAT[code]['levels'][level].split('、')

def template(ids,case='工况1',stage='制造',roles=()):
    plan={'目标':stage,'专项':{},'联查':[]}
    record={'专项':{},'联查':{}}
    for key in ids:
        m=CAT[key]
        limits={k:dict(单位=u,限值=None,依据='') for k,u,_ in m['metrics']}
        plan['专项'][key]={'适用依据':'','工况':{case:limits}}
        row={'分级':{v:dict(状态='',位置='',实证='',逐项=dict.fromkeys(checks(key,v),''),**empty_file()) for v in LEVELS[:STAGES[stage]]},
             '条件':dict.fromkeys(EXTRA[key],''),'测量':{k:dict(单位=u,实测=None) for k,u,_ in m['metrics']}}
        row.update(dict.fromkeys(SPECIAL.get(key,[])))
        if key=='E01':row.update(扣除来源='',折弯依据=empty_file())
        if key=='E11':row.update(垂直载荷下限N=None,下限依据='')
        if stage=='制造':row['签审记录']=empty_file()
        record['专项'][key]={case:row}
    plan['联查']=list(PEERS) if 'E12' in ids else sorted(set(roles))
    for role in plan['联查']:
        record['联查'][role]={**empty_file(),'复核':empty_file(),'同版对照':''}
    return {'工程计划':plan,'工程复核':record}

def metrics(key,limits,row,level):
    require(isinstance(limits,dict) and set(limits)=={k for k,_,_ in CAT[key]['metrics']},'工况指标清单不完整')
    for k,u,side in CAT[key]['metrics']:
        spec=limits[k]; value=row['测量'][k]
        x,y=value.get('实测'),spec.get('限值')
        require(spec.get('单位')==value.get('单位')==u and text(spec.get('依据'),4),k+' 单位或限值依据错误')
        require(number(x) and number(y) and min(x,y)>=0 and y>0,k+' 数值无效')
        if k in ('最大动态张力','响应时间','释放响应时间','满载质量','最大轴荷','实际拖挂质量','最大转弯直径'):
            require(x>0,k+' 须为正值')
        require(x>=y if side=='+' else x<=y,k+' 超出项目限值')
    if key=='E01':
        t,r,angle,total,flat,bd=[row.get(k) for k in SPECIAL[key]]
        require(all(number(x) for x in (t,r,angle,total,flat)) and min(t,total,flat)>0 and r>=0 and 0<angle<180,'折弯尺寸或角度无效')
        require(isinstance(bd,list) and bd and all(number(x) for x in bd),'缺逐弯实际扣除值')
        source=row.get('扣除来源')
        require(source in ('同条件试折','已验证工厂表','理论估算') and (level<4 or source!='理论估算'),'制造须有实际折弯扣除依据')
        if level==4:artifact(row['折弯依据'])
        predicted=total-math.fsum(bd)
        require(predicted>0 and math.isclose(abs(predicted-flat),row['测量']['展开绝对偏差']['实测'],abs_tol=1e-7,rel_tol=0),'展开偏差与逐弯扣除不一致')
    elif key=='E11':
        low=row.get('垂直载荷下限N')
        require(number(low) and 0<=low<=row['测量']['牵引点垂直载荷']['实测'] and text(row.get('下限依据'),4),'牵引点垂直载荷下限或依据不合格')
    elif key=='E02':
        lo,hi,a,b,l,h=[row.get(k) for k in SPECIAL[key]]
        require(all(number(x) for x in (lo,hi,a,b,l,h)) and 0<lo<=hi and 0<a<=b and l<=h,'孔轴极限尺寸无效')
        require(lo-b>=l-1e-9 and hi-a<=h+1e-9,'最坏极限间隙超范围（负数为过盈）')

def context(plan,obj,digest):
    signature=hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    return {'对象':obj,'图纸摘要':digest,'计划摘要':signature,
            '专项':{k:sorted(v['工况']) for k,v in plan['专项'].items()}}
def linked(role,item,ctx):
    asset=artifact(item)
    require(asset.suffix.lower() in EXT[role],role+' 需受支持的模型或视频副本，原生文件另在原软件核实')
    proof=artifact(item['复核'])
    script=Path(__file__).resolve().parents[2]/PEERS[role]/'scripts/audit.py'
    require(script.is_file(),role+' 相邻技能未安装')
    with tempfile.TemporaryDirectory() as tmp:
        c=Path(tmp)/'context.json'
        c.write_text(json.dumps(ctx,ensure_ascii=False),encoding='utf8')
        args=[sys.executable,'-B','-X','utf8',str(script),str(asset),'--review',str(proof),'--cad-context',str(c)]
        if '预期' in item:args+=['--expect',str(artifact(item['预期']))]
        task=subprocess.run(args,capture_output=True,encoding='utf8',errors='replace',timeout=900)
        require(task.returncode==0,role+' 联查失败 '+task.stderr[-350:])
        data=json.loads(task.stdout)
        require(data.get('sha256')==item['摘要'] and data.get('cad_context')==ctx,role+' 摘要或上下文不匹配')
        artifact(item);artifact(item['复核'])
        if '预期' in item:artifact(item['预期'])
        return {'版本':data['version'],'摘要':data['sha256'],'提示数':len(data['issues'])}

def audit(plan,record,obj,digest,mode='final',auto=(),required_roles=()):
    problems=[]; reports={}; levels={}
    try:
        require(text(obj,1),'缺对象名称')
        require(mode in ('preview','final'),'未声明用途')
        target=plan['目标']; rank=STAGES[target]
        require(mode=='preview' or rank==4,'正式工程交付需四级核查，阶段性成果仅供预览')
        codes=plan['专项']
        require(isinstance(codes,dict) and codes and set(codes)<=set(CAT),'空计划或未知专项')
        require(set(auto)<=set(codes),'漏专项 '+','.join(sorted(set(auto)-set(codes))))
        require(set(record['专项'])==set(codes),'复核专项与计划不一致')
        roles=plan['联查']
        require(isinstance(roles,list) and len(set(roles))==len(roles) and set(roles)<=set(PEERS),'联查类型错误')
        needed=set(required_roles)
        if 'E12' in codes:needed.update(PEERS)
        require(needed<=set(roles) and set(roles)==set(record['联查']),'缺三维或动画联查，或角色不一致')
        for code,m in codes.items():
            require(text(m.get('适用依据'),6),code+' 缺适用版本、条款或项目依据')
            cases=m['工况']
            require(isinstance(cases,dict) and cases and set(record['专项'][code])==set(cases),code+' 工况不完整')
            for case,limits in cases.items():
                require(text(case,1),'缺工况名称')
                key=code+'/'+case
                row=record['专项'][code][case]
                levels[key]={}
                for index,title in enumerate(LEVELS,1):
                    if index>rank:
                        levels[key][title]='未核'
                        continue
                    try:
                        item=row['分级'][title]
                        require(item['状态']=='通过' and text(item['位置']) and text(item['实证'],8),'缺通过结论、位置或实证')
                        artifact(item)
                        details=item['逐项']
                        require(set(details)==set(checks(code,title)),title+' 逐项清单不匹配')
                        for part,note in details.items():
                            require(text(note,4),'缺逐项实证 '+part)
                        if index==3:
                            for k in EXTRA[code]:require(text(row['条件'].get(k),3),'缺 '+k)
                            metrics(code,limits,row,rank)
                        if index==4:
                            artifact(row['签审记录'])
                            require(row['签审记录']['摘要']!=digest,'不得用交付物本身替代签审记录')
                            require(not any(x!='记录齐全' for x in levels[key].values()),'前级未通过')
                        levels[key][title]='记录齐全'
                    except (ValueError,KeyError,TypeError,OSError,AttributeError,OverflowError) as e:
                        levels[key][title]='缺项'
                        problems.append(f'{key} {title} {e}')
        for role in roles:
            try:
                item=record['联查'][role]
                if item.get('摘要')!=digest:
                    require(text(item.get('同版对照'),8),role+' 需提供源图与导出副本同版依据')
                reports[role]=linked(role,item,context(plan,obj,digest))
            except (ValueError,KeyError,TypeError,OSError,AttributeError,subprocess.TimeoutExpired) as e:problems.append(role+' '+str(e))
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as e:problems.append('计划或复核无效 '+str(e))
    return {'分级':levels,'联查':reports,'偏差':problems,'用途':mode,'说明':'仅核记录、摘要及所列指标，工程结论须专业复核'}

def roles_for(path,brief):
    roles={k for k,v in EXT.items() if path.suffix.lower() in v}
    if path.suffix.lower() in ('.sldprt','.sldasm','.prt','.ipt','.iam','.x_t','.iges','.igs','.catpart','.catproduct'):
        roles.add('三维')
    if path.suffix.lower()=='.blend':roles.update(PEERS)
    if any(x in brief for x in ('三维联查','三维模型','三维装配','三维建模')):roles.add('三维')
    if any(x in brief for x in ('动画联查','运动动画','动画交付','演示视频','运动仿真')):roles.add('动画')
    return roles

def inspect_doc(doc):
    f=artifact(doc)
    required=roles_for(f,doc.get('要求',''))
    return audit(doc['工程计划'],doc['工程复核'],doc['对象'],doc['摘要'],doc['用途'],suggest(doc.get('要求','')),required)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('file',nargs='?',type=Path)
    ap.add_argument('--template',nargs='+',choices=CAT)
    ap.add_argument('--stage',choices=STAGES,default='制造')
    ap.add_argument('--link',nargs='+',choices=PEERS,default=[])
    ap.add_argument('--context',action='store_true')
    args=ap.parse_args()
    try:
        if args.template:
            report=template(args.template,stage=args.stage,roles=args.link)
            report.update(对象='',文件='',摘要='',要求='',用途='final' if args.stage=='制造' else 'preview')
        else:
            doc=json.loads(args.file.read_text(encoding='utf-8-sig'))
            if args.context:
                artifact(doc)
                report=context(doc['工程计划'],doc['对象'],doc['摘要'])
            else:report=inspect_doc(doc)
        print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
        sys.exit(int(bool(report.get('偏差'))))
    except Exception as exc:sys.exit('未核完 '+str(exc))
