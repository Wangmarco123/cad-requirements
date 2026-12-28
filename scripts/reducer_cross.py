"""图册结构与计算书对账。仅列证据与差异，不签发合格结论。"""
import json,math,re,sys
from pathlib import Path
from atlas_parts import evaluate
from reducer_views import read,norm,digest
import pymupdf

N=r'([0-9]+(?:\.[0-9]+)?)'
LABEL={'齿数':'z','法向模数':'mn','模数':'mn','中心距':'a','分度圆直径':'d','齿顶圆直径':'da','齿根圆直径':'df','齿宽':'b','螺旋角':'beta','配对齿数':'mate','配对齿轮':'mate','压力角':'alpha','法向压力角':'alpha','理论公法线':'W','公法线理论长度':'W','跨齿数':'span'}


def report(file):
    if Path(file).suffix.lower()=='.pdf':
        with pymupdf.open(file) as d:
            return [(f'页{i+1}',[norm(t) for t in p.get_text().splitlines()]) for i,p in enumerate(d)]
    if Path(file).suffix.lower()!='.docx':raise ValueError('计算书须为 DOCX 或 PDF')
    from docx import Document
    d=Document(file)
    return [('正文',[norm(p.text) for p in d.paragraphs])]+[(f'表{i+1}',[norm(c.text) for row in t.rows for c in row.cells]) for i,t in enumerate(d.tables)]


def fields(words):
    for i,s in enumerate(words):
        key=LABEL.get(re.sub(r'(?:mn|m|z|a|b|da|df|d)?(?:/mm)?$','',s))
        if not key:continue
        vals=[]
        for v in words[i+1:i+13]:
            match=re.fullmatch(N+r'(?:mm|齿|°|±[0-9.]+)?',v)
            if not match:break
            vals.append(float(match[1]))
        if vals:yield key,vals,i


def columns(pages):
    for index,(loc,words) in enumerate(pages):
        data={}
        for k,row,i in fields(words):
            if k in data and data[k]!=row:data[k]=[]
            else:data[k]=row
        if '模数、齿数' in words:
            pairs=[]
            for s in words[words.index('模数、齿数')+1:]:
                m=re.fullmatch(N+r','+N,s)
                if not m:break
                pairs.append(list(map(float,m.groups())))
            if pairs:data['mn'],data['z']=map(list,zip(*pairs))
        z=data.get('z',[])
        if len(z)==2 and index+1<len(pages) and loc.startswith('页'):
            other,nextwords=pages[index+1]
            # 仅接受次页明确的小、大齿轮列顺序
            labels='|'.join(nextwords)
            if '小齿轮|大齿轮|分度圆直径' in labels and '小齿轮' in '|'.join(words) and '大齿轮' in '|'.join(words) and z[0]<z[1] and not any(k=='z' for k,v,i in fields(nextwords)):
                for k,v,i in fields(nextwords):
                    if k in ('d','da','df') and len(v)==2 and k not in data:data[k]=v
                loc+='及'+other
        for j,x in enumerate(z):
            yield loc,j,{k:v[j] for k,v in data.items() if len(v)==len(z)},z[j^1] if len(z)%2==0 else None


def assembly(words):
    text='|'.join(words)
    out=[]
    for stage,m,u,v,b,c,a,i in re.findall(r'(高速级|低速级)\|'+r'\|'.join([N,N,N,N+'/'+N,N,N]),text):
        out.append(dict(stage=stage,mn=float(m),mate=float(u),z=float(v),b=float(c),a=float(a),ratio=float(i)))
    for stage,u,v in re.findall(r'(高速级|低速级)\|'+N+'/'+N+r'(?=\||$)',text):
        a=re.search(stage[:2]+r'中心距\|'+N,text)
        m=re.search(stage+r'模数\|'+N,text)
        if a and m:out.append(dict(stage=stage,mn=float(m[1]),mate=float(u),z=float(v),a=float(a[1])))
    if not out:
        rows=dict((k,v) for k,v,_ in fields(words) if len(v)==2)
        if 'z' in rows:
            out.append(dict({k:v[1] for k,v in rows.items()},mate=rows['z'][0],stage='单级'))
    return out


def audit(plan):
    if not plan['revision'].strip():raise ValueError('须有同版核对记录')
    pages=report(plan['report'])
    issues=[];checks=[];drawings={};parts=[];stages=[];distances=[]
    def compare(field,x,y,tol,source):
        ok=abs(x-y)<=tol+1e-9
        checks.append([field,x,y,tol,source,ok])
        if not ok:issues.append(field+' 差异 '+source)
    extra=[]
    for index,row in enumerate(plan.get('parts',[])):
        result=evaluate(row)
        extra.append(result)
        issues.extend(f"专项{index} {row['kind']} "+x for x in result['issues'])
    for item in plan['drawings']:
        path=item['path']
        name=Path(path).name+'#'+str(item.get('page',1))
        if name in drawings:raise ValueError('重复图纸')
        r=read(path,item.get('page',1),item.get('scale'),item.get('layer'))
        w=r.pop('words');drawings[name]=r
        if 'auto' in item:
            from atlas_auto import analyze
            cfg=dict(item['auto'],path=path,page=item.get('page',1),sha256=r['sha256'])
            for key in ('layer','scale'):
                if key in item:cfg[key]=item[key]
            detail=analyze(cfg)
            r['auto']=detail
            issues.extend(name+' '+v for v in detail['issues'])
            if r['kind']=='shaft' and not r['steps'] and len(detail.get('axes',[]))==1:
                hits=detail['axes'][0]
                if hits and (len(hits)==1 or len(hits[0]['steps'])>len(hits[1]['steps'])):
                    r.update(steps=hits[0]['steps'],length=hits[0]['length'])
        if item.get('kind',r['kind'])!=r['kind']:issues.append(name+' 图种冲突')
        if item.get('sha256',r['sha256'])!=r['sha256']:issues.append(name+' 摘要变化')
        text='|'.join(w)
        issues.extend(name+' '+s for s in r['warnings'])
        if r['kind']=='assembly':
            stages.extend(assembly(w))
            distances.extend(r['distances']+r['dash_distances'])
            r['features']=[x for x in ('端盖','透盖','闷盖','轴承','油封','密封','油标','油尺','通气','放油','螺塞','定位销','吊环','箱座','箱盖','调整垫') if x in text]
            if 'mount' in item:
                spec=item['mount']
                matches=[g for g in r['grids'] if len(g['dy'])==len(spec['dy']) and abs(g['dx']-spec['dx'])<=.15 and all(abs(a-b)<=.15 for a,b in zip(g['dy'],spec['dy']))]
                if len(matches)!=1:issues.append(name+' 地脚孔距未唯一匹配')
                else:compare('安装孔外圈直径候选',matches[0]['d'],spec['d'],.15,name)
            for group in item.get('required',[]):
                if not any(s in text for s in group):issues.append(name+' 未找到附件文字 '+str(group))
        elif r['kind']=='gear':
            data={}
            for k,v,i in fields(w):
                if len(v)!=1:continue
                if k in data and data[k]!=v[0]:issues.append(name+' 重复冲突 '+k)
                data[k]=v[0]
            r['parameters']=data
            parts.append((name,r,item))
        elif r['kind']=='shaft':
            if not r['steps']:issues.append(name+' 未定位连续轴段');continue
            length=r['length']
            if not any(abs(m-length)<=.15 for m,_,_ in r['dimensions']) and not any(re.fullmatch(r'\(?'+N+r'\)?',s) and abs(float(s.strip('()'))-length)<=.15 for s in w):
                issues.append(name+' 未定位总长标注')
            matches=[]
            for loc,rows in pages:
                for i,t in enumerate(rows):
                    direct=re.search(r'(?:低速轴|输出轴)总长(?:为|=)?'+N,t)
                    if direct:matches.append((loc,float(direct[1])))
                    if '总长复核' in t and any(k in text for k in ('输出轴','低速轴')):
                        formula=re.search(r'L=([0-9.+]+)='+N+r'mm',''.join(rows[i+1:i+4]))
                        if formula:
                            values=list(map(float,formula[1].split('+')))
                            compare('轴段求和',sum(values),float(formula[2]),.01,loc)
                            matches.append((loc,float(formula[2])))
            if item.get('shaft_role')=='output' and len(matches)==1:
                compare('轴总长',length,matches[0][1],.15,name+' '+matches[0][0])
            else:issues.append(name+' 轴总长未唯一绑定计算书')
        else:issues.append(name+' 另核结构')
    if not stages:issues.append('未识别装配传动表')
    if not parts:issues.append('未识别齿轮零件图')
    for st in stages:
        if min(st['z'],st['mate'])<=0:raise ValueError('无效齿数')
        if 'ratio' in st:compare('齿数比',st['z']/st['mate'],st['ratio'],.005,st['stage'])
        if 'a' in st and distances:compare('轴线间距候选',min(distances,key=lambda x:abs(x-st['a'])),st['a'],.15,st['stage'])
        else:issues.append(st['stage']+' 未定位几何轴距')
    for st in stages:
        if not any((g['parameters'].get('z'),g['parameters'].get('mate'))==(st['z'],st['mate']) for _,g,_ in parts):
            issues.append(st['stage']+' 缺对应大齿轮图或参数')
    for name,r,item in parts:
        g=r['parameters']
        if not {'z','mn','mate'}<=g.keys() or min(g['z'],g['mn'],g['mate'])<=0:
            issues.append(name+' 缺齿数、模数或配对齿数');continue
        if 'beta' in g and 'beta' in item and abs(g['beta']-item['beta'])>.0001:issues.append(name+' 螺旋角与输入冲突')
        if not g['z'].is_integer() or not g['mate'].is_integer():raise ValueError('齿数非整数')
        found=[s for s in stages if s['z']==g['z'] and s['mate']==g['mate']]
        if len(found)!=1:issues.append(name+' 装配齿数不符或不唯一')
        rows=[(loc,j,c) for loc,j,c,mate in columns(pages) if c['z']==g['z'] and mate==g['mate']]
        if len(rows)!=1:issues.append(name+' 计算书齿数不符或不唯一')
        if item.get('standard_external') is not True or not item.get('basis','').strip():
            issues.append(name+' 未确认标准无变位外啮合');continue
        beta=g.get('beta',item.get('beta'))
        if beta is None or not 0<=abs(beta)<90:raise ValueError('螺旋角依据')
        m=g['mn'];d=m*g['z']/math.cos(math.radians(beta))
        theory=dict(d=d,da=d+2*m,df=d-2.5*m,a=d*(1+g['mate']/g['z'])/2,mn=m,beta=beta)
        if {'alpha','span'}<=g.keys():
            if not 0<g['alpha']<90 or not g['span'].is_integer() or not 1<=g['span']<g['z']:raise ValueError('压力角或跨齿数')
            alpha=math.radians(g['alpha']);at=math.atan(math.tan(alpha)/math.cos(math.radians(beta)))
            theory['W']=m*math.cos(alpha)*(math.pi*(g['span']-.5)+g['z']*(math.tan(at)-at))
        for source,data in [('图纸',g)]+[('总装'+s['stage'],s) for s in found]+[(loc+'列'+str(j+1),c) for loc,j,c in rows]:
            for k in sorted(theory.keys()&data.keys()):
                if source=='图纸' and k in ('mn','beta'):continue
                compare(k,theory[k],data[k],.005 if k not in ('mn','beta') else .0001,name+' '+source)
            if source!='图纸' and 'b' in g and 'b' in data:compare('齿宽',g['b'],data['b'],.01,name+' '+source)
        if rows and len(set(rows[0][2])&set(theory))<1:issues.append(name+' 计算书仅有齿数')
        if r['hubs']:
            outer=[max(h['diameters']) for h in r['hubs']]
            compare('齿顶圆候选',min(outer,key=lambda x:abs(x-theory['da'])),theory['da'],.15,name)
        else:issues.append(name+' 未定位齿顶圆')
    if plan.get('report_sha256',digest(plan['report']))!=digest(plan['report']):issues.append('计算书摘要变化')
    return dict(parts=extra,revision=plan['revision'],report=digest(plan['report']),drawings=drawings,stages=stages,checks=checks,issues=issues,scope='候选与差异清单，不作验收结论')


if __name__=='__main__':
    data=audit(json.loads(Path(sys.argv[1]).read_text('utf-8-sig')))
    print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
    sys.exit(int(bool(data['issues'])))
