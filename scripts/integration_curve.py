from pathlib import Path
import tempfile,json,math,sys
import fusion as f
from test_curve import stock
def sample():
 return dict(kind='loft',sections=[dict(z=z,outer=[[r*math.cos(i*math.pi/4),10*math.sin(i*math.pi/4)] for i in range(8)],inner=[[.7*r*math.cos(i*math.pi/4),7*math.sin(i*math.pi/4)] for i in range(8)]) for z,r in [(0,12),(10,15),(20,11)]])
def run():
 import cadquery as cq
 from PIL import Image
 sys.path.insert(0,str(f.ROOT.parent/f.PEERS['model']/'scripts'))
 import curve77
 with tempfile.TemporaryDirectory() as td:
  root=Path(td);step=root/'shell.step';obs=root/'obs.step';motion=root/'motion.json';img=root/'height.png'
  shape=curve77.loft(sample());cq.exporters.export(shape,str(step))
  cq.exporters.export(cq.Solid.makeSphere(2,(30,-20,10)),str(obs))
  pair=dict(mode='step',moving=str(step),moving_sha256=f.sha(step),fixed=str(obs),fixed_sha256=f.sha(obs),axis=[[30,0,0],[30,0,1]],shift=[0,0,0],gap=.01,degrees=-180)
  def link(job,role,file,**kw):return dict(job=job,role=role,item=dict(id='A',revision='1',path=str(file),sha256=f.sha(file),**kw))
  def track():
   motion.write_text(json.dumps(dict(id='A',revision='1',pairs=[pair])))
   return link('shell','animation',motion,mode='continuous')
  path=stock(root/'test.txt');grid=f.stock77.simulate(path)['grid']
  im=Image.new('L',(40,16));im.putdata([round(-v*100) for row in reversed(grid) for v in row]);im.save(img)
  p=dict(project='demo',revision='1',jobs=[dict(op='curve',id='shell',params=sample()),dict(op='stock',id='stock',params=path)],links=[link('shell','model',step,volume_tolerance=.01),track(),link('stock','visual',img,scale=100)])
  print(f.compute(p)['links'])
  pair['degrees']=180
  try:f.peer('animation',track()['item'])
  except ValueError as e:
   if '净距不足' not in str(e):raise
  else:raise AssertionError('中途漏碰')
if __name__=='__main__':run()
