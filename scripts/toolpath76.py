"""仅离线审核单刀毫米绝对坐标显式运动块。禁止把结果当成上机许可。"""
import math,re,hashlib
from pathlib import Path
from panel_cut import need,number

def check(p,motion=None):
 from shapely.geometry import Polygon,LineString,Point
 data=Path(p['file']).read_bytes();pos=p['start']
 radius=number(p['radius']);safe=p['safe'];limit=p['travel'];tol=number(p['sag'])
 need(len(pos)==3 and len(limit)==6 and all(math.isfinite(u) for u in [*pos,*limit,safe]) and pos[2]>=safe>0 and tol<radius,'起点或行程')
 fixtures=[]
 for x in p['clamps']:
  g=Polygon(x['outline']);need(g.is_valid and math.isfinite(x['top']),'夹具');fixtures.append((g,x['top']))
 floor=p['floor'];need(math.isfinite(floor) and floor<0,'切深')
 maxfeed=number(p['max_feed']);rpm=number(p['max_rpm'])
 def inside(q):return all(limit[k]<=q[k]<=limit[k+3] for k in range(3))
 need(inside(pos),'起点越程')
 ready=set();ended=False;spinning=False;feed=None;length=minutes=rapid=0.;n=0
 for line,raw in enumerate(data.decode('utf-8-sig').splitlines(),1):
  code=re.sub(r'\([^()]*\)',' ',raw.split(';')[0].upper()).strip()
  if not code:continue
  msg='第%d行 '%line
  need(not ended,msg+'结束后仍有指令')
  words=re.findall(r'[A-Z][+-]?(?:\d+(?:\.\d*)?|\.\d+)',code)
  need(words and ''.join(words)==re.sub(r'\s+','',code),msg+'语法或宏不支持')
  if all(w in ['G21','G90','G17','G94'] for w in words):ready.update(words);continue
  need(len(ready)==4,msg+'需明确毫米、绝对、XY平面、每分钟进给')
  if code in ('M5','M05','M30','M2'):
   need(pos[2]>=safe,msg+'未安全退刀')
   if code in ('M5','M05'):spinning=False
   else:need(not spinning,msg+'未停主轴');ended=True
   continue
  if len(words)==2 and any(w in ('M3','M03') for w in words):
   need(pos[2]>=safe and any(w[0]=='S' and 0<float(w[1:])<=rpm for w in words),msg+'主轴');spinning=True;continue
  need(re.fullmatch('G0?[0123]',words[0]),msg+'不支持指令 '+words[0])
  mode=int(words[0][1:]);v={x[0]:float(x[1:]) for x in words[1:]}
  need(len(v)==len(words)-1 and all(math.isfinite(x) for x in v.values()) and set(v)<=set('XYZFIJ') and set(v)&set('XYZ'),msg+'重复或未知字')
  if 'F' in v:feed=number(v['F']);need(feed<=maxfeed,msg+'进给超限')
  q=[v.get(k,x) for k,x in zip('XYZ',pos)]
  low=min(pos[2],q[2])
  need(inside(q) and low>=floor,msg+'超行程或切深')
  if mode==0:
   need((q[:2]==pos[:2] and q[2]>=pos[2]) or low>=safe,msg+'低位快移')
   need(q[:2]==pos[:2] or q[2]==pos[2],msg+'不支持斜向快移')
  else:need(spinning and feed,msg+'缺主轴或进给')
  pts=[pos[:2],q[:2]];distance=math.dist(pos,q);err=0
  if mode>=2:
   need('I' in v and 'J' in v and pos[2]==q[2],msg+'仅支持增量 IJ 等高圆弧')
   x,y=pos[0]+v['I'],pos[1]+v['J'];r=math.hypot(v['I'],v['J'])
   need(r>0 and abs(math.dist((x,y),q[:2])-r)<1e-7,msg+'圆弧半径不一致')
   a=math.atan2(pos[1]-y,pos[0]-x);b=math.atan2(q[1]-y,q[0]-x)
   sign=1 if mode==3 else -1;angle=((b-a)*sign)%(2*math.pi) or 2*math.pi
   steps=math.ceil(angle*max(2,math.sqrt(r/(8*tol))))
   need(steps<=100000,msg+'离散上限')
   pts=[[x+r*math.cos(a+sign*angle*i/steps),y+r*math.sin(a+sign*angle*i/steps)] for i in range(steps+1)]
   for j in range(4):
    u=j*math.pi/2
    if ((u-a)*sign)%(2*math.pi)<=angle:need(inside([x+r*math.cos(u),y+r*math.sin(u),q[2]]),msg+'弧中越程')
   distance=r*angle;err=tol+1e-7
  else:need(not set(v)&{'I','J'},msg+'非圆弧带IJ')
  geometry=LineString(pts) if mode>=2 or pos[:2]!=q[:2] else Point(q[:2])
  for g,h in fixtures:
   need(low>h or geometry.distance(g)>radius+err,msg+'刀具扫掠接近夹具')
  if motion:motion(mode,pts,pos[2],q[2])
  if mode:minutes+=distance/feed;length+=distance
  else:rapid+=distance
  pos=q;n+=1
 need(ended and length>0,'空路径或缺结束')
 return dict(blocks=n,feed_mm=length,rapid_mm=rapid,ideal_feed_min=minutes,sha256=hashlib.sha256(data).hexdigest())
