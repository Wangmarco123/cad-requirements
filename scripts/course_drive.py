"""课程设计串联传动复核。仅处理已明确分界面的稳态工况。"""
import json, math, sys
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def num(v, zero=False):
    require(type(v) in (int, float) and math.isfinite(v) and (v >= 0 if zero else v > 0), '无效数值 '+str(v))
    return v


def eta(x):
    require(num(x) <= 1, '效率超界')
    return x


def audit(p):
    require(p['revision'].strip() and p['source'].strip(), '缺任务书来源或版本')
    v, d, f, rpm, rated = map(num, (p['v'], p['D'], p['F'], p['rpm'], p['rated']))
    tol = num(p['speedTolerance'], True)
    require(tol < 1, '速度误差比例')
    stages = p['stages']
    require(stages and len(p['shafts']) == len(stages)+1, '每级前后须有轴')
    names = [x['name'] for x in p['shafts']]
    require(all(x.strip() for x in names) and len(set(names)) == len(names), '轴编号')
    ratios, centers = [], {}
    geometry = {}
    for j, s in enumerate(stages):
        if s['type'] == 'gear':
            z1, z2 = s['teeth']
            require(all(type(x) is int and x > 0 for x in (z1,z2)), '齿数')
            require(s['standard_external'] is True and 0 <= num(s['beta'], True) < 90, '仅标准无变位外啮合')
            ratios.append(z2/z1)
            centers[str(j)] = num(s['mn'])*(z1+z2)/(2*math.cos(math.radians(s['beta'])))
        elif s['type'] in ('bevel90', 'worm'):
            require(s['standard_external'] is True and s['basis'].strip(), '仅标准无变位，须列依据')
            require('ratio' not in s, '速比从齿数确定，不得重复指定')
            if s['type'] == 'bevel90':
                require(num(s['shaftAngle']) == 90 and s['straight'] is True, '仅正交直齿锥齿轮')
                z1, z2 = s['teeth']
                require(all(type(z) is int and z > 0 for z in (z1, z2)), '锥齿轮齿数')
                m = num(s['outerModule'])
                angle = math.degrees(math.atan2(z1, z2))
                fields = dict(d1=m*z1, d2=m*z2, delta1=angle, delta2=90-angle,
                              coneDistance=m*math.hypot(z1, z2)/2)
            else:
                require(s['wormDriver'] is True and num(s['shaftAngle']) == 90, '仅正交圆柱蜗杆主动')
                z1, z2 = s['starts'], s['wheelTeeth']
                require(all(type(z) is int and z > 0 for z in (z1, z2)), '蜗杆头数或蜗轮齿数')
                m, q = num(s['axialModule']), num(s['q'])
                centers[str(j)] = m*(q+z2)/2
                fields = dict(d1=m*q, d2=m*z2, leadAngle=math.degrees(math.atan2(z1, q)))
            ratios.append(z2/z1)
            geometry.update({key+'.'+str(j): val for key, val in fields.items()})
        else:
            require(s['type'] in ('belt','chain','coupling') and s['basis'].strip(), '外传动依据')
            ratios.append(num(s['ratio']))
            require(s['type']!='coupling' or ratios[-1]==1, '联轴器传动比')
    total = math.prod(ratios)
    speed = math.pi*d*rpm/(60000*total)
    eff = math.prod(eta(s['eta']) for s in stages)*math.prod(eta(x['eta']) for x in p['shafts'])
    work = f*speed/1000
    power = work/eff
    errors = []
    if abs(speed/v-1)>tol+1e-12:
        errors.append('工作速度超差')
    if rated+1e-10 < max(work,f*v/1000)/eff:
        errors.append('额定功率不足')
    out = dict(ratio=total, efficiency=eff, actualSpeed=speed, requiredKW=power,
               targetKW=f*v/1000/eff, drumTorque=f*d/2000)
    out.update(geometry)
    for j, x in enumerate(p['shafts']):
        torque = power*30000/(math.pi*rpm)
        for key,val in dict(rpm=rpm,Pin=power,Pout=power*x['eta'],Tin=torque,Tout=torque*x['eta']).items():
            out[x['name']+'.'+key]=val
        if j<len(stages):
            power *= x['eta']*stages[j]['eta']
            rpm /= ratios[j]
    for j,val in centers.items():
        out['center.'+j]=val
    for j,c in enumerate(p.get('chains',[])):
        def interval(pair):
            a,b=pair
            require(num(a)<=num(b), '极限尺寸次序')
            return a,b
        low,high=interval(c['space'])
        require(c['parts'] and c['basis'].strip(), '缺尺寸链依据')
        for pair in c['parts']:
            a,b=interval(pair)
            low-=b
            high-=a
        lower,upper=c['allow']
        require(all(type(t) in (int,float) and math.isfinite(t) for t in (lower,upper)) and lower<=upper,'间隙范围')
        out[f'gapMin.{j}'],out[f'gapMax.{j}']=low,high
        if low<lower-1e-9 or high>upper+1e-9:
            errors.append(f'尺寸链{j}极限间隙越界')
    if 'bath' in p:
        bath=p['bath']
        require(bath['basis'].strip() and bath['wheels'], '油位依据')
        lo,hi=bath['levels']
        require(num(lo,True)<=num(hi,True),'油位上下限')
        lower,upper=lo,hi
        for j,w in enumerate(bath['wheels']):
            center,diam,min_depth,max_depth=w
            require(num(min_depth,True)<=num(max_depth)<=num(diam),'浸油范围')
            bottom=num(center)-diam/2
            require(bottom>0,'齿顶与箱底干涉')
            lower=max(lower,bottom+min_depth)
            upper=min(upper,bottom+max_depth)
            out[f'dipLow.{j}']=lo-bottom
            out[f'dipHigh.{j}']=hi-bottom
        if lower>upper+1e-9:
            errors.append('给定区间内无共同油位')
        elif lower>lo+1e-9 or upper<hi-1e-9:
            errors.append('油位波动范围越界')
    require(all(math.isfinite(v) for v in out.values()),'结果溢出')
    needed = {'report':set(out), 'assembly':{'ratio'}|{'center.'+j for j in centers}}
    for role, keys in p.get('extra',{}).items():
        require(keys and set(keys)<=out.keys(),'附加对账项')
        needed.setdefault(role,set()).update(keys)
    for role,keys in needed.items():
        record=p.get('evidence',{}).get(role,{})
        if record.get('revision')!=p['revision']:
            errors.append(role+' 缺件或版本不符')
            continue
        for key in sorted(keys):
            row=record.get('values',{}).get(key)
            if not row:
                errors.append(role+' 漏项 '+key)
                continue
            measured,places,location=row
            require(type(measured) in (int,float) and math.isfinite(measured) and type(places) is int and 0<=places<=9 and location.strip(),'对账记录')
            if (out[key]>0 and measured<=0) or abs(measured-out[key])>0.5*10**(-places)+1e-10:
                errors.append(role+' '+location+' '+key+' 不符')
    return dict(values=out,issues=errors,scope='仅复算及录入值对账，需原图实测与专业复核')


if __name__=='__main__':
    try:
        result=audit(json.loads(Path(sys.argv[1]).read_text('utf-8-sig')))
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        sys.exit(1 if result['issues'] else 0)
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError,AttributeError,OSError) as e:
        print('输入错误',e)
        sys.exit(2)
