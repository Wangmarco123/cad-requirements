"""同一块带窗 L 形板、组合孔和侧钻，贯穿四技能。"""
import tempfile,sys,json,copy
from pathlib import Path
import fusion as f

def sample():
 d=dict(diameter=6,depth=24,id='edge',face='side',segment=0,along=24,z=9,margin=1,type='blind',source='demo',group='join')
 face=dict(diameter=12,depth=12,id='cup',face='A',xy=[25,21],margin=1,type='blind',source='demo',group='join')
 panel=dict(id='A1',material='demo',grain='v',qty=1,thickness=18,bands=[1]*6,hardware={'joint':1},outline=[[0,0],[100,0],[100,50],[50,50],[50,100],[0,100]],windows=[[[60,10],[70,10],[70,20],[60,20]]],drills=[d,face])
 return dict(example=True,revision='V1',project='DEMO',jobs=[dict(op='profile',id='unit',params=dict(panels=[panel]))])

def test():
 import cadquery as cq
 from PIL import Image,ImageDraw
 from itertools import product
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);p=sample()
  step=root/'a.step';png=root/'a.png';track=root/'a.json'
  points=[(1,1),(99,1),(99,49),(49,49),(49,99),(1,99)]
  part=cq.Workplane('XY').polyline(points).close().extrude(18).val()
  part=part.cut(cq.Solid.makeBox(10,10,18,(60,10,0))).cut(cq.Solid.makeCylinder(6,12,(25,21,18),(0,0,-1))).cut(cq.Solid.makeCylinder(3,24,(25,1,9),(0,1,0)))
  cq.exporters.export(part,str(step))
  im=Image.new('L',(101,101));g=ImageDraw.Draw(im);g.polygon([(x,100-y) for x,y in points],fill=255);g.rectangle((60,80,70,90),fill=0);g.ellipse((19,73,31,85),fill=0);im.save(png)
  pair=dict(mode='hinge',moving=points,fixed=[[150,0],[170,0],[170,80],[150,80]],pivot=[1,1],shift=[0,0],gap=1,degrees=90)
  track.write_text(json.dumps(dict(id='A1',revision='V1',pairs=[pair])),'utf8')
  def link(role,path,**kw):return dict(role=role,job='unit',item=dict(path=str(path),id='A1',revision='V1',sha256=f.sha(path),**kw))
  p['links']=[link('model',step,volume_tolerance=.001),link('visual',png,origin=[0,100],scale=1,max_fraction=0),link('animation',track,mode='continuous')]
  p['required_links']={'unit':{'A1':list(f.PEERS)}}
  f.export(p,root/'out')
  out=json.loads((root/'out/report.json').read_text('utf8'))
  if len(out['links'])!=3 or out['results']['unit']['profiles']['A1']['area']!=7004:raise AssertionError(out)
  print(out['links'])
if __name__=='__main__':test()
