"""异形柜板。外环逆时针，成品 XY，板面 B=0，A=厚度。"""
import math
from collections import Counter
from shapely.geometry import Polygon, Point,LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from panel_cut import need, number,count

def ring(pts):
 need(len(pts)>=3 and all(len(x)==2 and all(math.isfinite(v) for v in x) for x in pts),'二维点')
 p=Polygon(pts)
 need(p.is_valid and p.area>0 and p.exterior.is_ccw and len(set(map(tuple,pts)))==len(pts),'外环须逆时针、不重复、无自交')
 return p

def profile(s):
 t=number(s['thickness']);outer=ring(s['outline'])
 need(len(s['bands'])==len(s['outline']),'逐边封边')
 base=Polygon(outer.exterior,s['windows'])
 need(base.is_valid and base.area>0,'内窗')
 vertices=s['outline'];edges=[]
 for a,b,width in zip(vertices,vertices[1:]+vertices[:1],s['bands']):
  width=number(width,True);d=math.dist(a,b);u,v=(b[0]-a[0])/d,(b[1]-a[1])/d
  edges.append((a[0]-width*v,a[1]+width*u,u,v))
 pts=[]
 for i,(x,y,u,v) in enumerate(edges):
  a,b,c,d=edges[i-1];det=u*d-v*c
  need(abs(det)>1e-9,'共线边请先合并')
  offset=((a-x)*d-(b-y)*c)/det
  pts.append([x+offset*u,y+offset*v])
 for i,(_,_,u,v) in enumerate(edges):
  x,y=pts[i];a,b=pts[(i+1)%len(pts)]
  need((a-x)*u+(b-y)*v>1e-8,'封边吃掉整段')
 blank=Polygon(pts,s['windows'])
 need(blank.is_valid and blank.area>0 and base.buffer(1e-8).covers(blank),'净料断裂或内窗贯通')
 blank=orient(blank,1)
 path=list(blank.exterior.coords)
 drills=[];groups={}
 for d in s['drills']:
  need(d['source'].strip() and d['id'] and d['id'] not in [x['id'] for x in drills],'孔号或来源')
  rad=number(d['diameter'])/2;depth=number(d['depth']);edge=number(d['margin'],True)
  if d['face'] in ('A','B'):
   x,y=d['xy'];z=t if d['face']=='A' else 0
   axis=[0,0,-1 if z else 1]
   pt=Point(x,y)
   need(blank.contains(pt) and blank.boundary.distance(pt)>=rad+edge,'面孔越界')
   need(depth==t if d['type']=='through' else d['type']=='blind' and depth<t,'面孔深度')
  else:
   need(d['face']=='side' and d['type']=='blind','侧孔仅支持盲孔')
   i=d['segment'];need(type(i)==int and 0<=i<len(path)-1,'净料边序')
   a,b=path[i:i+2];length=math.dist(a,b)
   dx,dy=[(v-u)/length for u,v in zip(a,b)]
   pos=number(d['along']);z=number(d['z'])
   need(min(pos,length-pos,z,t-z)>=rad+edge,'侧孔边距')
   x,y=a[0]+dx*pos,a[1]+dy*pos;axis=[-dy,dx,0]
   def p(u,v):return (x+dx*u-dy*v,y+dy*u+dx*v)
   w=rad+edge
   swept=Polygon([p(-w,0),p(w,0),p(w,depth+edge),p(-w,depth+edge)])
   need(blank.buffer(1e-8).covers(swept) and blank.contains(Point(p(0,depth))),'侧孔穿窗或越界')
  drills.append(dict(id=d['id'],start=[x,y,z],axis=axis,radius=rad,depth=depth))
  if d.get('group'):groups.setdefault(d['group'],[]).append(d['id'])
 need(all(len(g)>1 for g in groups.values()),'组合孔缺配对')
 return dict(id=s['id'],stock=list(map(list,path[:-1])),windows=[list(map(list,r.coords))[:-1] for r in blank.interiors],thickness=t,area=blank.area,finished_area=base.area,drills=drills,groups=groups,grain=s['grain'])

def assembly(p):
 parts={};hardware=Counter();area=Counter()
 for s in p['panels']:
  need(s['id'] and s['id'] not in parts and s['material'].strip() and s['grain'] in ('u','v','none'),'板件信息')
  r=profile(s);qty=count(s['qty'])
  # 相同形状仅按同工序实例累加
  parts[s['id']]=dict(r,qty=qty,material=s['material'])
  area[s['material']+'/'+str(s['thickness'])]+=qty*r['area']
  for k,n in s['hardware'].items():hardware[k]+=count(n)*qty
 need(parts,'空柜')
 return dict(profiles=parts,areas=dict(area),hardware=dict(hardware))

def loft(p):
 # 任意平面户型的通高侧壁：端点为已确认的两端退让，斜顶沿边线性插值
 pts=p['floor'];ring(pts)
 need(len(pts)==len(p['heights'])==len(p['sides']),'顶点或侧壁缺失')
 panels=list(p.get('extra',[]))
 for i,s in enumerate(p['sides']):
  if s is None:continue
  j=(i+1)%len(pts);length=math.dist(pts[i],pts[j]);l,r=map(lambda x:number(x,True),s['inset'])
  h0,h1=number(p['heights'][i]),number(p['heights'][j])
  width=number(length-l-r)
  panels.append(dict(s,outline=[[0,0],[width,0],[width,h1-(h1-h0)*r/length],[0,h0+(h1-h0)*l/length]]))
 return assembly(dict(panels=panels))


def export(result,root):
 import ezdxf,json,csv,hashlib
 root.mkdir()
 with (root/'operations.csv').open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['图号','工序号','起点X','起点Y','起点Z','方向X','方向Y','方向Z','半径','深度'])
  index={}
  for i,(k,p) in enumerate(result['profiles'].items(),1):
   doc=ezdxf.new('R2010',units=4);m=doc.modelspace()
   for name in ('OUTLINE','WINDOW','FACE_A','FACE_B','SIDE_AXIS'):doc.layers.add(name)
   m.add_lwpolyline(p['stock'],close=True,dxfattribs={'layer':'OUTLINE'})
   for window in p['windows']:m.add_lwpolyline(window,close=True,dxfattribs={'layer':'WINDOW'})
   for j,d in enumerate(p['drills'],1):
    w.writerow([i,j,*d['start'],*d['axis'],d['radius'],d['depth']])
    x,y,z=d['start'];u,v,a=d['axis']
    if a:m.add_circle((x,y),d['radius'],dxfattribs={'layer':'FACE_A' if a<0 else 'FACE_B'})
    else:m.add_line((x,y),(x+u*d['depth'],y+v*d['depth']),dxfattribs={'layer':'SIDE_AXIS'})
   path=root/f'{i}.dxf'
   with path.open('x',encoding='ascii') as stream:doc.write(stream)
   actual=ezdxf.readfile(path)
   need(actual.units==4 and len(actual.modelspace())==1+len(p['windows'])+len(p['drills']),'导出不一致')
   index[k]=dict(file=path.name,qty=p['qty'],sha256=hashlib.sha256(path.read_bytes()).hexdigest(),order=[d['id'] for d in p['drills']])
 (root/'index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),'utf8')
