import unittest,copy
import mill78 as m

def demo(n=5):
 axes=[dict(type='table',pivot=[0,0,0],unit=[1,0,0]),dict(type='head',unit=[0,1,0])][:n-3]
 return dict(axes=axes,limits=[[-20,20]]*n,rates=[50]*n,stock=[-4,-4,-4,4,4,0],step=.5,tool='flat',radius=1,flute=6,holder_radius=2,holder_length=3,fixtures=[],path=[dict(t=0,q=[-2,0,2,0,0][:n]),dict(t=1,q=[-2,0,-2,0,0][:n],mode='cut'),dict(t=2,q=[2,0,-2,12,10][:n],mode='cut')])
class Axis(unittest.TestCase):
 def test_rotary(self):
  for n in (4,5):
   p=demo(n);r=m.simulate(p);self.assertGreater(r['removed_mm3'],0)
   self.assertEqual(sum(v['removed'] for v in r['segments'])*.125,r['removed_mm3'])
   p['path'][-1]['q'][3]=21
   with self.assertRaises(ValueError):m.simulate(p)
 def test_layout(self):
  p=demo();p['axes'][1].update(type='table',pivot=[0,0,0])
  self.assertGreater(m.simulate(p)['removed_mm3'],0)
  p['axes'][0]['type']=p['axes'][1]['type']='head'
  self.assertGreater(m.simulate(p)['removed_mm3'],0)
 def test_pose(self):
  import numpy as np
  p=demo()
  tip,d=m.pose(p,[0,2,0,90,0])
  np.testing.assert_allclose(tip,[0,0,-2],atol=1e-9)
  np.testing.assert_allclose(d,[0,1,0],atol=1e-9)
 def test_clamp(self):
  with self.assertRaises(ValueError):m.simulate(dict(demo(),fixtures=[dict(centre=[0,0,1],radius=.1)]))
 def test_speed(self):
  with self.assertRaises(ValueError):m.simulate(dict(demo(),rates=[1]*5))
 def test_rapid(self):
  p=demo();p['path'][1]['mode']='rapid'
  with self.assertRaises(ValueError):m.simulate(p)
 def test_goal(self):
  with self.assertRaises(ValueError):m.simulate(dict(demo(),target=[[[0]]]))
if __name__=='__main__':unittest.main()
