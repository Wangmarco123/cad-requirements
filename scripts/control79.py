"""离线 G61.1 逐段停准模型。禁止直接驱动机床。"""
import math,re,hashlib
from panel_cut import need

def replay(text,p):
    names=p['letters']
    need(re.fullmatch('XYZ[ABC]{1,2}',names) and len(set(names))==len(names),'轴序')
    q=list(p['start'])
    limits,rates,acc=p['limits'],p['rates'],p['accel']
    need(all(len(x)==len(names) for x in (q,limits,rates,acc)) and all(math.isfinite(v) and v>0 for v in [*rates,*acc]),'动力参数')
    def valid(x):
        return all(math.isfinite(v) and math.isfinite(l) and math.isfinite(h) and l<=v<=h for v,(l,h) in zip(x,limits))
    need(valid(q),'初始位置')
    path=[dict(q=q,t=0.)]
    absolute=True
    motion=feed=None
    inverse=ended=spin=tcp=False
    rpm=0
    switched=False
    for line,raw in enumerate(text.splitlines(),1):
        def ok(cond,msg):need(cond,f'L{line} {msg}')
        body=re.sub(r'\([^()]*\)',' ',raw.upper()).split(';')[0].strip()
        if not body:continue
        ok(not ended,'结束后仍有指令')
        data={}
        pos=0
        while pos<len(body):
            m=re.compile(r'\s*([A-Z])\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))').match(body,pos)
            ok(m,'未知语法')
            pos=m.end()
            k=m[1];v=float(m[2])
            ok(math.isfinite(v) and k in names+'NGMSF','未知字或非有限数')
            if k=='G':
                group=next((str(i) for i,g in enumerate(((0,1),(90,91),(93,94),(21,),(61.1,),(17,),(40,),(49,),(80,))) if v in g),None)
                ok(group is not None,'不支持 G'+m[2])
                k=group
            ok(k not in data,'重复字或模态冲突')
            data[k]=v
        if '8' in data:
            motion=None
            ok('0' not in data,'G80冲突')
        motion=data.get('0',motion)
        if '1' in data:absolute=data['1']==90
        if '2' in data:
            if inverse!=(data['2']==93):feed=None
            inverse=data['2']==93
        if 'F' in data:
            feed=data['F'];ok(feed>0,'进给')
        rpm=data.get('S',rpm)
        ok(rpm>=0 and (not spin or rpm>0),'转速')
        moving=any(a in data for a in names)
        code=data.get('M')
        if code in (428,429):
            ok(p.get('profile')=='linuxcnc-xyzac-demo' and names=='XYZAC' and not moving and tcp==(code==429),'未定义或错序的运动学切换')
            tcp=code==428;switched=True
        elif code in (2,30):
            ok(not moving and not tcp,'结束块或坐标模式')
            ended=True
        elif code in (3,4,5):
            spin=code!=5
            ok(not spin or rpm>0,'主轴转速缺失')
        else:ok(code is None,'未知M码')
        if not moving:continue
        ok(motion is not None and (p.get('profile')!='linuxcnc-xyzac-demo' or tcp),'运动模式')
        x=[(data[a] if absolute else b+data[a]) if a in data else b for a,b in zip(names,q)]
        ok(valid(x),'行程')
        delta=[abs(a-b) for a,b in zip(x,q)]
        target=0.
        if motion:
            ok(spin and feed and (not inverse or 'F' in data),'主轴或进给缺失')
            target=60/feed*(1 if inverse else math.hypot(*delta[:3]) or math.hypot(*delta[3:]))
        if x==q:continue
        # 同步路径参数 s=0..1，三角形或梯形速度曲线
        vmax=min(v/d for d,v in zip(delta,rates) if d)
        amax=min(a/d for d,a in zip(delta,acc) if d)
        v=min(vmax,math.sqrt(amax),1/target if target else vmax)
        rise=v/amax
        dt=1/v+rise
        tick=p['cycle_s']
        ok(math.isfinite(tick) and tick>0 and math.isfinite(dt),'周期')
        duration=math.ceil(dt/tick)*tick
        ok(math.isfinite(duration) and path[-1]['t']+duration>path[-1]['t'],'时间溢出')
        path.append(dict(q=x,t=path[-1]['t']+duration,line=line,mode='cut' if motion else 'rapid',
                         ramp_s=rise*duration/dt,peak=[d*v*dt/duration for d in delta],requested_s=target))
        q=x
    need(ended and len(path)>1,'缺结束指令或有效位移')
    return dict(path=path,sha256=hashlib.sha256(text.encode()).hexdigest(),seconds=path[-1]['t'],
                space='TCP-program-only' if switched else 'axis',policy='exact-stop-model')

def cycles(report,period,budget=2000000):
    """流式产生各插补周期的指令位置，未包含驱动器动态。"""
    need(math.isfinite(period) and period>0 and report['seconds']/period<=budget,'周期数超限')
    rows=report['path']
    yield rows[0]['q']
    for left,right in zip(rows,rows[1:]):
        dt=right['t']-left['t']
        n=round(dt/period)
        need(n>0 and abs(n*period-dt)<period*1e-5,'周期不一致')
        r=right['ramp_s']
        for k in range(1,n+1):
            t=dt*k/n
            u=min(t,dt-t)
            s=(u*u/(2*r) if u<r else u-r/2)/(dt-r)
            if t>dt/2:s=1-s
            yield right['q'] if k==n else [a+(b-a)*s for a,b in zip(left['q'],right['q'])]

def feedback(report,period,actual,tolerance):
    """从零时刻对齐，逐周期比较等间隔实测轴位。"""
    from itertools import zip_longest
    need(report['space']=='axis','TCP坐标不能直接与轴反馈比较')
    n=len(report['path'][0]['q'])
    need(len(tolerance)==n and all(math.isfinite(x) and x>=0 for x in tolerance),'跟随误差限值')
    worst=[0.]*n
    for tick,(ref,row) in enumerate(zip_longest(cycles(report,period),actual)):
        need(ref is not None and row is not None and len(row)==n and all(math.isfinite(x) for x in row),'缺帧、多帧或无效反馈')
        for j,(x,y) in enumerate(zip(ref,row)):
            worst[j]=max(worst[j],abs(x-y))
            need(worst[j]<=tolerance[j],f'周期{tick} 第{j+1}轴跟随超差')
    return worst

def mill(text,p):
    from mill78 import simulate
    report=replay(text,p)
    need(report['space']=='axis','TCP程序须经对应机床逆解')
    need(''.join(a['letter'] for a in p['axes'])==p['letters'][3:],'转轴对应')
    return report,simulate(dict(p,path=report['path']))

if __name__=='__main__':
    import json,sys
    from pathlib import Path
    print(json.dumps(replay(Path(sys.argv[1]).read_bytes().decode('utf8'),json.loads(Path(sys.argv[2]).read_text('utf8'))),allow_nan=False))
