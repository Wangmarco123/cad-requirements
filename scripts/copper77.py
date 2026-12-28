"""独立复核 KiCad 同层异网直线铜轨；其余对象保留原生 DRC。"""
import re,math,json
from pathlib import Path
from shapely.geometry import LineString
from shapely.strtree import STRtree

def tracks(path):
 s=Path(path).read_text('utf-8-sig')
 stack=[];nodes=[]
 for t in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+',s):
  if t=='(':stack.append([])
  elif t==')':
   x=stack.pop()
   if len(stack)==1 and x and x[0] in ('net','segment'):nodes.append(x)
   if stack and len(stack)>1:stack[-1].append(x)
  elif stack:stack[-1].append(t)
 if stack:raise ValueError('板文件截断')
 nets={x[1]:x[2].strip('"') for x in nodes if x[0]=='net' and len(x)==3}
 rows=[];lines=[]
 for x in nodes:
  if x[0]!='segment':continue
  r={u[0]:u[1:] for u in x[1:] if isinstance(u,list)}
  g=LineString([list(map(float,r[k])) for k in ('start','end')])
  width=float(r['width'][0]);net=r.get('net',['0'])[0].strip('"')
  if not g.is_valid or not math.isfinite(width) or width<=0:raise ValueError('线段参数')
  rows.append((r['layer'][0],nets.get(net,net),width/2));lines.append(g)
 tree=STRtree(lines);hits=[];maxr=max((x[2] for x in rows),default=0)
 for i,g in enumerate(lines):
  layer,n,r=rows[i]
  for j in tree.query(g.buffer(r+maxr+1e-8)):
   if j<=i:continue
   l,m,t=rows[j]
   if l!=layer or (m==n and n not in ('','0')):continue
   if g.distance(lines[j])<=r+t+1e-9:hits.append([i,int(j),n,m,layer])
 return dict(segments=len(rows),contacts=hits)

