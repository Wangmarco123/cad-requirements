from pathlib import Path
import sys,tempfile,json
from test_axis import demo
import fusion as f

def sample():
 block=dict(kind='joinery',style='double',width=80,depth=40,thickness=30,length=16,tenon_width=10,tenon_depth=12,clearance=.2)
 return dict(project='demo',revision='1',example=True,jobs=[dict(id='wood',op='curve',params=block),dict(id='mill5',op='mill',params=demo()),dict(id='mill4',op='mill',params=demo(4))])

def run():
 import cadquery as cq
 from PIL import Image
 sys.path.insert(0,str(f.ROOT.parent/f.PEERS['model']/'scripts'))
 import join78
 with tempfile.TemporaryDirectory() as td:
  p=sample();d=Path(td);a=d/'a.step';b=d/'b.step';png=d/'map.png';traj=d/'path.json'
  shape=join78.build(p['jobs'][0]['params'])
  cq.exporters.export(shape,str(a))
  cq.exporters.export(cq.Workplane('XY').sphere(4).translate((20,10,0)),str(b))
  def link(job,role,path,**kw):return dict(job=job,role=role,item=dict(path=str(path),sha256=f.sha(path),revision='1',id='piece',**kw))
  row=dict(mode='chain',moving=str(a),fixed=str(b),moving_sha256=f.sha(a),fixed_sha256=f.sha(b),gap=.01,moving_axes=[dict(kind='P',unit=[1,0,0],limits=[-300,300]),dict(kind='R',pivot=[0,0,0],unit=[0,0,1],limits=[-60,60])],fixed_axes=[dict(kind='P',unit=[0,0,1],limits=[-5,5])],keys=[dict(time=0,moving=[-250,-30],fixed=[-2]),dict(time=1,moving=[-230,30],fixed=[2])])
  def motion():
   traj.write_text(json.dumps(dict(id='piece',revision='1',pairs=[row])))
   return link('wood','animation',traj,mode='continuous')
  matrix=f.mill78.simulate(demo())['projection']
  im=Image.new('L',(16,16));im.putdata([i for line in matrix for i in line]);im.save(png)
  p['links']=[link('wood','model',a,volume_tolerance=.001),motion(),link('mill5','visual',png)]
  result=f.compute(p)
  print(result['links'],[result['results'][k]['removed_mm3'] for k in ('mill4','mill5')])
  row['keys'][1]['moving'][0]=250
  try:f.peer('animation',motion()['item'])
  except ValueError as e:
   if '净距不足' in str(e):return
   raise
  raise AssertionError('中段干涉漏检')
if __name__=='__main__':run()
