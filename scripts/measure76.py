"""第三路证据复算。逐项公式或原始文件回读；不执行用户表达式。"""
import math,hashlib,json,csv
from pathlib import Path
from panel_cut import need,number,count

def filehash(path):
 f=Path(path)
 need(f.is_file() and f.stat().st_size,'空文件')
 return hashlib.sha256(f.read_bytes()).hexdigest()
def inspect(k,a,p):
 from shapely.geometry import Polygon,Point
 from fab_geometry import contours
 out={}
 def n(key):return number(p[key])
 def same(key,v):
  if type(v) in (float,int):
   tol=number(p.get('tol',0),True)
   need(type(a[key]) in (float,int) and math.isfinite(v) and math.isfinite(a[key]) and abs(v-a[key])<=(0 if type(v)==int and key.endswith(('数','量')) else tol),k+' 复算 '+key)
  else:need(v==a[key],k+' 核验 '+key)
  out[key]=v
 def minimum(key,field):need(a[key]>=n(field),key);out[key]=a[key]-p[field]
 def evidence():
  # 与原始导出表通过对象键独立关联，防止行次错配
  with Path(p['table']).open(encoding='utf-8-sig',newline='') as f:
   rows=list(csv.DictReader(f))
  key=p['join'];need(key in a and rows,'未指定主键')
  match=[r for r in rows if r[key]==str(a[key])]
  need(len(match)==1 and all(match[0][field].strip()==str(v) for field,v in a.items()),'来源表缺项、重号或字段不一致')
  out['table']=filehash(p['table'])
 if k=='018':
  for i,key in enumerate(('宽度','高度')):same(key,p['max'][i]-p['min'][i])
  need(a['可见状态'] in p['states'],'动态块状态')
 elif k in ('028','071'):
  r=contours(p);same('闭环数',r['loops']);out.update(r)
  if k=='071':need(p['layers'][a['切割层']]=='cut' and p['layers'][a['雕刻层']]=='etch','层用途')
 elif k in ('035','039'):
  g=Polygon(p['boundary'],p['deduct']);need(g.is_valid and g.area>0,'面积边界')
  same('净面积' if k=='039' else '铺装净面积',g.area)
  if k=='039':same('扣减面积',Polygon(p['boundary']).area-g.area)
 elif k=='036':
  need(a['吊顶标高']-p['floor']>=n('height') and p['soffit']-a['吊顶标高']>=n('void') and a['检修口'] in p['access'],'吊顶或检修');out['净高']=a['吊顶标高']-p['floor']
 elif k in ('038','058','119','195'):
  ids=p['instances'];need(ids and len(set(ids))==len(ids),'重复实例');same('数量',len(ids))
  if k=='038':out['洞口合计']=len(ids)*number(a['宽度'])*number(a['高度'])
 elif k in ('046','087','115','178'):
  x,y=p['boxes'];need(len(x)==len(y)==6 and all(b[i+3]>b[i] for i in range(3) for b in (x,y)),'包围盒')
  gaps=[max(x[i]-y[i+3],y[i]-x[i+3]) for i in range(3)]
  need(max(gaps)>=0,'相交');same('净距',math.hypot(*(max(g,0) for g in gaps)));minimum('净距','gap')
 elif k=='047':
  ang=math.radians(p['angle']);x,y,z=p['offset'];u,v,h=p['origin']
  same('东坐标',u+x*math.cos(ang)-y*math.sin(ang));same('北坐标',v+x*math.sin(ang)+y*math.cos(ang));same('高程',h+z)
 elif k=='049':same('坡度',(p['start_z']-p['end_z'])/n('run'))
 elif k=='053':
  pts=p['centres'];same('孔数',len(pts));u,v=[sorted({q[i] for q in pts}) for i in (0,1)]
  need(len(u)>1 and len(v)>1 and len(set(map(tuple,pts)))==len(pts)==len(u)*len(v),'非完整矩形阵列')
  for key,axis in [('排距',v),('列距',u)]:
   for x,y in zip(axis,axis[1:]):same(key,y-x)
   need(a[key]>number(a['孔径']),'相邻孔相交')
 elif k=='059':
  steps=p['order'];need(len(steps)==len(set(steps)) and all(steps.index(x)<steps.index(y) for x,y in p['before']),'装配先后');same('步骤',steps.index(a['装配件'])+1)
 elif k in ('061','062','067','070','171','174'):
  if k=='061':same('重建错误数',len(p['errors']))
  if k=='062':same('自由度',count(p['variables'])-count(p['rank']));same('冲突数',len(p['conflicts']))
  if k in ('067','070'):
   need(p['solids'] and all(number(v)>0 for v in p['solids']),'空实体');same('实体数',len(p['solids']))
   if k=='070':same('包围盒',','.join(str(v) for v in p['bounds']));need(len(p['bounds'])==3 and min(p['bounds'])>0,'尺寸')
  if k in ('171','174'):
   from native76 import reports
   r=reports(p);same('ERC错误数' if k=='171' else 'DRC错误数',r['erc' if k=='171' else 'drc'])
   out.update(r)
   if k=='174':minimum('线宽','width');minimum('间距','spacing')
 elif k in ('063','066'):
  x,y=map(float,str(a['比例']).split(':'));ratio=number(x)/number(y)
  need(abs(n('paper')-ratio*n('model'))<=number(p['tol'],True),'出图比例')
  if k=='066':same('投影尺寸',p['model'])
  else:need(a['投影方向'] in p['directions'],'投影方向')
  out['ratio']=ratio
 elif k=='065':
  from math import isclose
  m=json.loads(a['变换']);need(len(m)==4 and all(len(r)==4 for r in m) and m[3]==[0,0,0,1] and all(math.isfinite(x) for r in m for x in r),'矩阵')
  for i in range(3):
   for j in range(3):need(isclose(sum(m[i][t]*m[j][t] for t in range(3)),int(i==j),abs_tol=1e-7),'非刚体')
  det=sum(m[0][i]*(m[1][(i+1)%3]*m[2][(i+2)%3]-m[1][(i+2)%3]*m[2][(i+1)%3]) for i in range(3))
  need(det>0,'镜像');out['det']=det
 elif k in ('064','069','181','182','187','189'):
  key={'064':'数值','069':'重建值','181':'验收值','182':'实测值','187':'说明值','189':'重建尺寸'}[k]
  if k=='182':need(p['basis'] in ('实测','客户确认','模型实测'),'照片估算')
  value=math.dist(p['a'],p['b'])*n('scale');same(key,value)
  if k in ('069','189'):same('输入值' if k=='069' else '参数值',value)
 elif k=='073':
  v=number(a['最小内角半径'])-number(a['刀径'])/2;need(v>=0 and a['补偿侧'] in p['sides'],'刀具不可达');out['余量']=v
 elif k in ('074','116'):
  w,h,t=p['stock'];l,r,b,u=[number(x,True) for x in p['bands']]
  if k=='074':same('长度',w);same('宽度',h);same('厚度',t)
  else:same('净料长',number(w-l-r));same('净料宽',number(h-b-u))
 elif k=='075':same('配合间隙',number(a['槽宽'])-number(a['板厚']))
 elif k=='076':
  v=n('thickness')-number(a['孔深']);need(v>=number(p['wall'],True) and a['面别'] in p['faces'],'孔深');out['余壁']=v
 elif k=='079':
  values=p['samples'];need(values and max(abs(x-p['nominal']) for x in values)<=number(a['公差'],True),'超差');out['极差']=max(values)-min(values)
 elif k in ('080','095','180','185','194'):
  f=Path(p['file']).resolve()
  if k=='095':need(f.is_relative_to(Path(p['root']).resolve()) and f==(Path(p['root'])/a['相对路径']).resolve(),'参照路径')
  if k=='080':need(Path(a['文件']).name==f.name,'文件名')
  same(next(x for x in a if x.endswith('摘要')),filehash(f))
 elif k in ('104','112'):
  same('开孔宽度' if k=='104' else '嵌入宽度',n('appliance')+sum(number(v,True) for v in p['sides']))
 elif k in ('105','165'):same('标高',p['upstream']-n('run')*p['slope'])
 elif k in ('111','114','183'):
  same({'111':'内净宽','114':'跨度','183':'轴距'}[k],abs(p['end']-p['start'])-sum(p['deduct']))
  if k=='183':same('墙厚',math.dist(p['face1'],p['face2']))
 elif k=='113':same('斜板角度',math.degrees(math.atan2(p['rise'],n('run'))));minimum('层距','height')
 elif k=='117':same('横距',abs(p['end'][0]-p['start'][0]));same('纵距',abs(p['end'][1]-p['start'][1]))
 elif k=='118':same('门宽',number((n('width')-(count(a['门数'])+1)*number(a['门缝'],True))/a['门数']))
 elif k=='137':same('踏步高',n('rise')/count(a['踏步数']))
 elif k=='138':same('中心',','.join(str((u+v)/2) for u,v in zip(p['min'],p['max'],strict=True)));same('标高',p['bottom']+n('height')/2)
 elif k=='159':same('管顶标高',a['管底标高']+n('od'))
 elif k=='162':same('孔距',math.dist(p['a'],p['b']));same('中心高',p['base']+n('offset'))
 elif k=='168':minimum('净宽','required_width');minimum('转弯半径','required_radius')
 elif k=='172':
  pt=Point(*map(float,a['坐标'].split(',')));region=Polygon(p['outline'],p['holes']);need(region.is_valid and region.contains(pt) and 0<=a['方向']<360,'板外或角度');out['边距']=region.boundary.distance(pt)
 elif k=='173':same('焊盘数',len(set(p['pads'])));need(len(p['pads'])==a['焊盘数'],'焊盘重号')
 elif k=='175':
  need(a['单位']=='mm' and Path(a['钻孔文件']).name==Path(p['file']).name,'钻孔单位/文件名')
  s=Path(p['file']).read_text('ascii');need('M48' in s and 'METRIC' in s and s.strip().endswith('M30'),'钻孔文件格式');out['digest']=filehash(p['file'])
 elif k=='177':
  same('安装孔',len(p['holes']));need(len(set(map(tuple,p['holes'])))==len(p['holes'])>0,'重复孔');same('板厚',sum(p['stack']))
 else:
  evidence()
  if k in ('034','088','098','188'):out['审阅证据']=filehash(p['approval'])
  if k in ('037','040','120'):need(a[{'037':'立面图号','040':'引用页','120':'图号'}[k]] in p['sheets'],'缺引用页')
  if k=='179':need(a['端子号']!=a['对端'] and p['reverse'][str(a['对端'])]==a['端子号'],'端子回路')
  if k=='176':need(a['贴装面'] in ('F','B'),'板面')
 need(out,'无复算');return out
