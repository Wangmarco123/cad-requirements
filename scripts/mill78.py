"""四五轴显式刀位离线仿真。输入为刀尖与工作台旋转轴的同步时间序列。"""
import math,hashlib
import numpy as np
from panel_cut import need,number

def rot(u,angle):
 x,y,z=u;v=np.array(u);s=math.sin(math.radians(angle));c=math.cos(math.radians(angle))
 return c*np.eye(3)+(1-c)*np.outer(v,v)+s*np.array([[0,-z,y],[z,0,-x],[-y,x,0]])

def pose(p,q):
 # 逆向工作台运动映射至毛坯局部坐标系。头轴围绕 TCP 旋转。
 tip=np.array(q[:3],float);direction=np.array([0.,0.,1.])
 axes=list(zip(p['axes'],q[3:],strict=True))
 for a,v in reversed(axes):
  if a['type']=='head':direction=rot(a['unit'],v)@direction
 for a,v in axes:
  if a['type']=='table':
   pivot=np.asarray(a['pivot']);R=rot(a['unit'],-v)
   tip=pivot+R@(tip-pivot);direction=R@direction
 return tip,direction

def simulate(p):
 axes=p['axes'];n=len(axes)
 need(n in (1,2) and len(p['path'])>1,'需要四轴或五轴同步刀位')
 for a in axes:
  need(a['type'] in ('head','table') and len(a['unit'])==3 and abs(math.hypot(*a['unit'])-1)<1e-9,'旋转轴定义')
  if a['type']=='table':need(len(a['pivot'])==3 and all(map(math.isfinite,a['pivot'])),'回转中心')
 if n==2 and axes[0]['type']==axes[1]['type']:need(np.linalg.norm(np.cross(*[a['unit'] for a in axes]))>1e-8,'旋转轴平行')
 box=np.array(p['stock'],float);step=number(p['step']);r=number(p['radius']);length=number(p['flute']);hr=number(p['holder_radius']);hl=number(p['holder_length'])
 need(box.shape==(6,) and np.isfinite(box).all() and np.all(box[3:]>box[:3]),'毛坯')
 need(p['tool'] in ('ball','flat') and step<=r/2 and length>r,'刀具或网格')
 dims=[math.ceil(x/step) for x in box[3:]-box[:3]]
 need(math.prod(dims)<=750000,'网格过大，请分区')
 pitch=(box[3:]-box[:3])/dims;half=np.linalg.norm(pitch)/2
 xyz=np.indices(dims).reshape(3,-1).T
 pts=box[:3]+(xyz+.5)*pitch
 left=np.ones(len(pts),bool);core=np.zeros(len(pts),bool);halo=np.zeros(len(pts),bool)
 limits=p['limits'];speeds=p['rates']
 need(len(limits)==len(speeds)==3+n,'轴数')
 def validate(row):
  q=row['q']
  need(math.isfinite(row['t']) and len(q)==3+n and all(math.isfinite(x) and lo<=x<=hi for x,(lo,hi) in zip(q,limits)),'轴限位')
  return np.array(q,float)
 def bound(a,b):
  rad=max(np.linalg.norm(a[:3]),np.linalg.norm(b[:3]))+length+hl+max(r,hr)
  speed=np.linalg.norm(a[:3]-b[:3])
  for ax,x,y in zip(axes,a[3:],b[3:]):
   d=math.hypot(*ax['pivot']) if ax['type']=='table' else 0
   speed+=(rad+d)*math.radians(abs(x-y));rad+=2*d
  return speed
 def hit(x,z,lo,hi,radius,margin):return (x<=(radius+margin)**2)&(z>=lo-margin)&(z<=hi+margin)
 steps=0;tracks=[];last=-1
 for index,(s,e) in enumerate(zip(p['path'],p['path'][1:])):
  a,b=validate(s),validate(e);dt=e['t']-s['t']
  need(dt>0 and all(abs(i-j)<=dt*number(v) for i,j,v in zip(a,b,speeds)),'轴速度或时间')
  need(e['mode'] in ('rapid','cut'),'运动类型')
  count=max(1,math.ceil(bound(a,b)/(step*.5)));steps+=count+1
  need(steps*len(pts)<=100000000,'仿真预算超限，请分段')
  margin=step*.25;before=int(left.sum())
  for j in range(count+1):
   tip,u=pose(p,a+(b-a)*(j/count));v=pts-tip;z=v@u
   radial=np.maximum(0,np.einsum('ij,ij->i',v,v)-z*z)
   def cutter(m):
    if p['tool']=='flat':return hit(radial,z,0,length,r,m)
    return hit(radial,z,r,length,r,m)|(radial+(z-r)**2<=(r+m)**2)
   for clamp in p['fixtures']:
    c=np.array(clamp['centre'],float)-tip;h=float(c@u);rho=max(0,float(c@c)-h*h)
    m=number(clamp['radius'])+margin
    need(not hit(rho,h,0,length,r,m) and not hit(rho,h,length,length+hl,hr,m),'夹具包络干涉')
   need(not (left & hit(radial,z,length,length+hl,hr,half+margin)).any(),'刀柄接近余料')
   if e['mode']=='rapid':need(not (left&cutter(half+margin)).any(),'快移接近余料')
   else:
    halo|=cutter(margin+half);core|=cutter(-half);left &= ~cutter(0)
  tracks.append(dict(segment=index,samples=count+1,removed=before-int(left.sum())))
 need(not left.all(),'无去料')
 mask=left.reshape(dims);unit=float(np.prod(pitch))
 if 'target' in p:
  goal=np.asarray(p['target']);need(goal.shape==mask.shape and np.isin(goal,[0,1]).all(),'目标体素尺寸')
  need(np.array_equal(goal,mask),'过切或残料')
 return dict(shape=dims,removed_mm3=round(int((~left).sum())*unit,9),removed_bounds_mm3=[float(core.sum()*unit),float(halo.sum()*unit)],uncertain_cells=int((~core&halo).sum()),segments=tracks,projection=mask.sum(axis=2).T[::-1].tolist(),digest=hashlib.sha256(mask.tobytes()).hexdigest())

