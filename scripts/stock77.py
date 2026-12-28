"""三轴平底刀和球刀高度场离线仿真。"""
import math
from panel_cut import need,number
def simulate(p):
 import numpy as np
 from toolpath76 import check
 x,y,w,h,z=p['stock'];step=number(p['step']);r=number(p['radius'])
 need(all(math.isfinite(i) for i in [x,y,w,h,z]) and w>0 and h>0 and z<0 and step<=r/2 and p['tool'] in ('flat','ball'),'毛坯或刀具')
 nx,ny=math.ceil(w/step),math.ceil(h/step)
 need(nx*ny<=2000000,'网格超限')
 dx=w/nx;dy=h/ny
 grid=np.zeros((ny,nx));xs=x+dx*(np.arange(nx)+.5);ys=y+dy*(np.arange(ny)+.5)
 def motion(mode,points,start,end):
  if not mode:return
  for a,b in zip(points,points[1:]):
   u,v=b[0]-a[0],b[1]-a[1]
   i,j=np.searchsorted(xs,[min(a[0],b[0])-r,max(a[0],b[0])+r])
   k,l=np.searchsorted(ys,[min(a[1],b[1])-r,max(a[1],b[1])+r])
   X=xs[None,i:j]-a[0];Y=ys[k:l,None]-a[1]
   need(start==end or u==v==0,'暂不支持斜坡下刀')
   t=np.clip((X*u+Y*v)/(u*u+v*v),0,1) if u or v else 0
   dist=(X-u*t)**2+(Y-v*t)**2
   hs=min(start,end)+(r-np.sqrt(np.maximum(0,r*r-dist)) if p['tool']=='ball' else 0)
   cut=np.where(dist<=r*r,hs,0)
   need(not np.any(cut<z),'切穿毛坯底')
   grid[k:l,i:j]=np.minimum(grid[k:l,i:j],cut)
 report=check(p,motion)
 need(np.any(grid<0),'未检测到材料去除')
 report.update(removed=float(-grid.sum()*dx*dy),bottom=float(grid.min()),shape=[ny,nx])
 if 'target' in p:
  goal=np.array(p['target'],float);tol=number(p['tolerance'],True)
  need(goal.shape==grid.shape and np.isfinite(goal).all(),'目标高度场')
  need((np.abs(grid-goal)<=tol).all(),'过切或残料超差')
 if p.get('output_grid'):report['grid']=grid.tolist()
 return report
