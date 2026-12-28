"""显式单位、单项复算。限值来自经确认的项目依据。"""
import math
from decimal import Decimal,ROUND_HALF_UP
from graphlib import TopologicalSorter

def need(cond,msg):
    if not cond:raise ValueError(msg)

def num(x,low=None):
    need(type(x) in (int,float) and math.isfinite(x) and (low is None or x>=low),'无效数值或单位 '+str(x))
    return x

def pos(x):
    need(num(x)>0,'必须为正')
    return x

def text(x):
    need(isinstance(x,str) and x.strip() and x.strip() not in ('待定','待确认','无','-','TBD'),'缺少文字依据')
    return x.strip()

def unique(rows,key):
    need(isinstance(rows,list) and rows,'清单为空')
    out={text(r[key]):r for r in rows}
    need(len(out)==len(rows),'重复编号 '+key)
    return out

def cpm(tasks):
    jobs=unique(tasks,'id')
    graph={}
    for k,v in jobs.items():
        deps=v['after']
        need(isinstance(deps,list) and set(deps)<=jobs.keys() and len(set(deps))==len(deps),'前置工序异常')
        need(type(v['days'])==int and v['days']>0,'工期须为正整数天')
        graph[k]=deps
    order=list(TopologicalSorter(graph).static_order())
    table={}
    for k in order:
        start=max((table[i]['EF'] for i in graph[k]),default=0)
        table[k]=dict(ES=start,EF=start+jobs[k]['days'])
    duration=max(v['EF'] for v in table.values())
    for k in reversed(order):
        end=min((table[j]['LS'] for j in order if k in graph[j]),default=duration)
        ls=end-jobs[k]['days']
        table[k].update(LS=ls,LF=end,float_days=ls-table[k]['ES'])
    return dict(days=duration,schedule=table,critical=[k for k in order if not table[k]['float_days']])

def quantities(rows):
    parts=unique(rows,'id')
    bill={};detail={}
    for k,r in parts.items():
        code=text(r['code']);unit=r['unit'];label=text(r['name']);spec=text(r['spec'])
        text(r['source']);text(r['rule'])
        dims=r.get('dims_m')
        if r.get('measure')=='IFC':
            dims=[pos(r['solid_m3'])]
        else:
            need(isinstance(dims,list) and len(dims)=={'m':1,'m2':2,'m3':3,'件':0}[unit],'量纲错误')
        count=r['count']
        need(type(count)==int and count>0,'件数错误')
        gross=math.prod((Decimal(str(pos(x))) for x in dims),start=Decimal(1))*count
        q=gross-Decimal(str(num(r['deduct'],0)))
        need(q>0 and (unit!='件' or r['deduct']==0),'扣减异常')
        item=bill.setdefault(code,dict(name=label,unit=unit,spec=spec,quantity=0))
        need((item['unit'],item['name'],item['spec'])==(unit,label,spec),'同码异项或异单位')
        item['quantity']=float(Decimal(str(item['quantity']))+q)
        detail[k]=dict(code=code,gross=float(gross),net=float(q),source=r['source'])
    return detail,bill

def price(bill,rates):
    need(set(rates)==set(bill),'清单与单价不对应')
    amounts={};materials={}
    for k,item in bill.items():
        rate=rates[k]
        need(rate['unit']==item['unit'],'价格单位不符')
        for key in ('source','period','region','basis'):text(rate[key])
        need(all(rate[t]==next(iter(rates.values()))[t] for t in ('period','region','basis')),'计价时点、地区或口径不统一')
        q=Decimal(str(item['quantity']))
        unit=Decimal(str(num(rate['yuan'],0)))
        mat=Decimal(str(num(rate['material_yuan'],0)))
        need(mat<=unit,'材料费超过综合单价')
        amounts[k]=(q*unit).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
        materials[k]=(q*mat).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
    return dict(amounts={k:str(v) for k,v in amounts.items()},yuan=str(sum(amounts.values())),material_yuan=str(sum(materials.values())))

def calc(k,r):
    if k=='B01':
        need(len(set(text(x) for x in r['disciplines']))>=2,'缺跨专业会审范围')
        text(r['matrix'])
        if r['issues']==[]:
            return dict(closed=[],evidence=text(r['clearance']))
        rows=unique(r['issues'],'id')
        for v in rows.values():
            for field in ('sheet','discipline','problem','owner','evidence'):text(v[field])
            need(v['status']=='已关闭','会审项未关闭')
        return dict(closed=list(rows))
    if k=='B02':
        out={}
        for key,v in unique(r['nodes'],'id').items():
            text(v['datum'])
            values=[num(v[i]) for i in ['plan_mm','elevation_mm','section_mm','detail_mm']]
            out[key]=max(values)-min(values)
            need(out[key]<=num(v['tol_mm'],0),'同基准特征超差 '+key)
        return out
    if k=='B09':
        b,h,fc,fy,alpha,limit=[pos(r[x]) for x in ('b_mm','h0_mm','fc_MPa','fy_MPa','alpha1','xi_limit')]
        need(r['mode']=='单筋矩形正截面' and 0<limit<1,'截面不适用')
        m=pos(r['M_kNm'])*1e6
        stress=alpha*fc*b
        z=h*h-2*m/stress
        need(z>0,'超单筋截面范围')
        x=2*m/stress/(h+math.sqrt(z))
        area=math.fsum(math.pi*pos(d)**2/4 for d in r['bars_mm'])
        req=max(pos(r['min_As_mm2']),stress*x/fy)
        depth=area*fy/stress
        need(max(depth,x)<=limit*h and area>=req,'受压区超限或实配不足')
        return dict(required_mm2=req,provided_mm2=area,Mu_kNm=area*fy*(h-depth/2)/1e6)
    if k=='B10':
        need(r['mode']=='普通螺栓群轴心纯剪' and type(r['n'])==int,'只核等分剪力')
        demand=pos(r['V_kN'])/pos(r['n'])
        cap=min(pos(r['shear_kN']),pos(r['bearing_kN']))
        need(demand<=cap,'单栓承载超限')
        return dict(per_bolt_kN=demand,ratio=demand/cap)
    if k=='B11':
        b,h=pos(r['b_mm']),pos(r['h_mm'])
        loads=r['effects_kN'];need(loads,'缺作用效应')
        values={}
        for name,v in unique(r['combinations'],'name').items():
            f=v['factors'];need(set(f)==set(loads),'组合不全')
            values[name]=math.fsum(num(loads[i])*num(f[i]) for i in f)
        return dict(area_mm2=b*h,Ix_mm4=b*h**3/12,Wx_mm3=b*h**2/6,combinations_kN=values,envelope_kN=[min(values.values()),max(values.values())])
    if k=='B12':
        need(r['mode']=='矩形基础轴心受压','偏心基础另算')
        text(r['borehole'])
        p=pos(r['F_total_kN'])/(pos(r['b_m'])*pos(r['l_m']))
        s=math.fsum(num(i['delta_kPa'],0)*pos(i['h_m'])/pos(i['Es_MPa']) for i in unique(r['layers'],'id').values())*pos(r['psi'])
        need(p<=pos(r['fa_kPa']) and s<=pos(r['allow_mm']),'地基压力或简化压缩量超限')
        return dict(p_kPa=p,compression_mm=s)
    if k=='B13':
        text(r['crs']);text(r['datum'])
        out={}
        for i,v in unique(r['points'],'id').items():
            a,b=v['design_m'],v['measured_m']
            need(len(a)==len(b)==3,'缺三维坐标')
            dx,dy,dz=[(num(x)-num(y))*1000 for x,y in zip(b,a)]
            need(math.hypot(dx,dy)<=num(r['xy_mm'],0)+1e-8 and abs(dz)<=num(r['z_mm'],0)+1e-8,'点位超差 '+i)
            out[i]=[dx,dy,dz]
        return out
    if k=='B14':
        grade=(num(r['z1_m'])-num(r['z0_m']))/pos(r['run_m'])
        need(abs(grade)<=pos(r['max_grade']),'道路纵坡超限')
        b,h=pos(r['width_m']),pos(r['depth_m'])
        A=b*h
        q=A*(A/(b+2*h))**(2/3)*math.sqrt(pos(r['slope']))/pos(r['manning_n'])
        need(q>=pos(r['design_m3s']),'矩形明渠过流能力不足')
        return dict(grade=grade,capacity_m3s=q)
    if k=='B15':return cpm(r['tasks'])
    if k=='B16':
        return {field:text(r[field]) for field in ('工程概况','施工部署','资源计划','施工方法','质量控制','安全措施','应急预案','环境保护','验收安排')}
    raise ValueError('未知专项 '+k)
