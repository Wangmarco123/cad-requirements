import csv,json,tempfile,unittest,math,copy
from pathlib import Path
from integration_deep import sample
import fusion as f
from test_fusion import drawing
from measure76 import inspect
from profiles76 import profile,loft
from toolpath76 import check

def fixture(k,root):
 file=root/'file.drl';file.write_text('M48\nMETRIC\nM30','ascii')
 h=f.sha(file)
 table=root/'t.csv';a={name:'A' for name in f.INDEX[k]['fields']}
 p=dict(table=str(table),join=next(iter(a)),approval=str(file),sheets=['A'],reverse={'B':'A'})
 if k=='179':a['对端']='B'
 if k=='176':a['贴装面']='F'
 with table.open('w',encoding='utf8',newline='') as g:
  w=csv.DictWriter(g,fieldnames=list(a));w.writeheader();w.writerow(a)
 if k in ('028','071'):
  d=root/'sample.dxf';drawing(d)
  p=dict(file=str(d),sag=.01,layers={'0':'cut','E':'etch'})
  a.update(闭环数=2)
  if k=='071':a.update(切割层='0',雕刻层='E')
  else:a.update(孤点数=0,重线数=0)
 if k in ('171','174'):
  r=root/'check.json';r.write_text(json.dumps(dict(source='A',kicad_version='10',violations=[],unconnected_items=[],schematic_parity=[],sheets=[dict(violations=[])])))
  p=dict(erc=str(r),drc=str(r),erc_source='A',drc_source='A',width=1,spacing=1)
  if k=='171':a['ERC错误数']=0
  else:a.update(线宽=1,间距=1,DRC错误数=0)
 for codes,actual,proof in [
 ('018',dict(宽度=4,高度=3),dict(min=[1,1],max=[5,4],states=['A'])),
 ('035 039',dict(铺装净面积=12,净面积=12,扣减面积=4),dict(boundary=[[0,0],[4,0],[4,4],[0,4]],deduct=[[[1,1],[3,1],[3,3],[1,3]]])),
 ('036',dict(吊顶标高=3),dict(floor=0,height=2,soffit=4,void=1,access=['A'])),
 ('038 058 119 195',dict(宽度=1,高度=2,数量=2),dict(instances=['1','2'])),
 ('046 087 115 178',dict(净距=1),dict(boxes=[[0,0,0,1,1,1],[2,0,0,3,1,1]],gap=1)),
 ('047',dict(东坐标=1,北坐标=2,高程=4),dict(angle=0,offset=[1,2,3],origin=[0,0,1])),
 ('049',dict(坡度=.5),dict(start_z=3,end_z=2,run=2)),
 ('053',dict(孔径=1,排距=2,列距=3,孔数=4),dict(centres=[[0,0],[3,0],[0,2],[3,2]])),
 ('059',dict(步骤=2),dict(order=['X','A'],before=[['X','A']])),
 ('061',dict(重建错误数=0),dict(errors=[])),
 ('062',dict(自由度=0,冲突数=0),dict(variables=3,rank=3,conflicts=[])),
 ('063 066',dict(比例='1:2',投影尺寸=4),dict(paper=2,model=4,directions=['A'],tol=0)),
 ('064 069 181 182 187 189',dict(数值=5,重建值=5,验收值=5,实测值=5,说明值=5,重建尺寸=5,输入值=5,参数值=5),dict(a=[0,0],b=[3,4],scale=1,basis='实测')),
 ('065',dict(变换='[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]'),{}),
 ('067 070',dict(实体数=2,包围盒='1,2,3'),dict(solids=[1,2],bounds=[1,2,3])),
 ('073',dict(最小内角半径=3,刀径=4),dict(sides=['A'])),
 ('074 116',dict(长度=10,宽度=8,厚度=2,净料长=8,净料宽=6),dict(stock=[10,8,2],bands=[1]*4)),
 ('075',dict(配合间隙=1,槽宽=3,板厚=2),{}),
 ('076',dict(孔深=2),dict(thickness=3,wall=1,faces=['A'])),
 ('079',dict(公差=1),dict(samples=[2,3],nominal=3)),
 ('080 095 180 185 194',dict(文件=file.name,相对路径=file.name,摘要=h,文件摘要=h,脚本摘要=h),dict(file=str(file),root=str(root))),
 ('104 112',dict(开孔宽度=5,嵌入宽度=5),dict(appliance=3,sides=[1,1])),
 ('105 165',dict(标高=2),dict(upstream=3,run=2,slope=.5)),
 ('111 114 183',dict(内净宽=4,跨度=4,轴距=4,墙厚=2),dict(start=1,end=6,deduct=[1],face1=[0,0],face2=[0,2])),
 ('113',dict(斜板角度=45,层距=2),dict(rise=1,run=1,height=2)),
 ('117',dict(横距=4,纵距=1),dict(start=[0,2],end=[4,3])),
 ('118',dict(门数=2,门宽=3,门缝=1),dict(width=9)),
 ('137',dict(踏步高=2,踏步数=4),dict(rise=8)),
 ('138',dict(中心='1.0,1.0',标高=1),dict(min=[0,0],max=[2,2],bottom=0,height=2)),
 ('159',dict(管底标高=1,管顶标高=2),dict(od=1)),
 ('162',dict(孔距=5,中心高=3),dict(a=[0,0],b=[3,4],base=1,offset=2)),
 ('168',dict(净宽=4,转弯半径=5),dict(required_width=3,required_radius=5)),
 ('172',dict(坐标='1,1',方向=90),dict(outline=[[0,0],[2,0],[2,2],[0,2]],holes=[])),
 ('173',dict(焊盘数=2),dict(pads=['1','2'])),
 ('175',dict(单位='mm',钻孔文件=file.name),dict(file=str(file))),
 ('177',dict(安装孔=2,板厚=3),dict(holes=[[0,0],[2,2]],stack=[1,2]))]:
  if k in codes.split():a.update({x:y for x,y in actual.items() if x in a});p=proof
 return a,p
class Deep(unittest.TestCase):
 def test_mitre(self):
  s=sample()['jobs'][0]['params']['panels'][0]
  self.assertEqual(profile(s)['area'],7004)
  s['drills'][0]['z']=1
  with self.assertRaises(ValueError):profile(s)
 def test_loft(self):
  s=dict(id='side',qty=1,material='X',grain='v',thickness=18,bands=[0]*4,inset=[0,0],hardware={},windows=[],drills=[])
  self.assertEqual(loft(dict(floor=[[0,0],[100,0],[0,100]],heights=[100,200,100],sides=[s,None,None]))['profiles']['side']['area'],15000)
 def test_path(self):
  with tempfile.TemporaryDirectory() as t:
   x=Path(t)/'demo.txt'
   p=dict(file=x,start=[0,0,10],travel=[-10,-10,-5,30,30,20],floor=-2,safe=5,sag=.001,radius=1,max_feed=500,max_rpm=1000,clamps=[])
   src='G17 G90 G94 G21\nS900 M3\nG1 Z-1 F100\nG3 X10 Y0 I5 J0\nG0 Z10\nM5\nM30'
   x.write_text(src);self.assertAlmostEqual(check(p)['feed_mm'],11+5*math.pi)
   for a,b in [('Z-1','Z-3'),('G3','G0'),('I5','I6'),('G90','G91'),('S900','S2000'),('F100','F900'),('G1 Z','G0 Z'),('G1 Z','G81 Z')]:
    x.write_text(src.replace(a,b))
    with self.assertRaises(ValueError):check(p)
   x.write_text(src)
   with self.assertRaises(ValueError):check(dict(p,clamps=[dict(top=1,outline=[[4,-6],[6,-6],[6,-4],[4,-4]])]))
def make(k):
 def test(self):
  with tempfile.TemporaryDirectory() as t:
   a,p=fixture(k,Path(t));row=dict(id='01',expected=a.copy(),actual=a,proof=p,source='plan',target='delivery')
   r=f.compute(dict(project='test',revision='1',cases={k:[row]},jobs=[]))
   self.assertTrue(r['measured'][k]['01'])
   with self.assertRaises((KeyError,ValueError,TypeError,IndexError)):inspect(k,{}, {})
 return test
for k,v in f.INDEX.items():
 if v['fields']:setattr(Deep,'test_evidence_'+k,make(k))
if __name__=='__main__':unittest.main()
