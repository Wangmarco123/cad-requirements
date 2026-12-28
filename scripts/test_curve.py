import tempfile,unittest
from pathlib import Path
from copper77 import tracks
from stock77 import simulate
def stock(file):
 file.write_text('G17 G90 G94 G21\nS900 M3\nG1 Z-1 F100\nG1 X9\nG0 Z10\nM5\nM30','ascii')
 return dict(file=str(file),start=[1,2,10],travel=[-10,-10,-5,30,30,20],floor=-2,safe=5,sag=.001,radius=1,max_feed=500,max_rpm=1000,clamps=[],stock=[0,0,10,4,-2],step=.25,tool='flat',output_grid=True)
class TestCurve(unittest.TestCase):
 def test_contacts(self):
  with tempfile.TemporaryDirectory() as td:
   f=Path(td)/'a'
   for l,n,y,count in [('F.Cu',2,1,1),('B.Cu',2,1,0),('F.Cu',1,1,0),('F.Cu',2,-1,0)]:
    f.write_text(f'(kicad_pcb(segment(start 0 0)(end 2 0)(layer "F.Cu")(width 0.2)(net 1))(segment(start 1 -2)(end 1 {y})(layer "{l}")(width 0.2)(net {n})))')
    self.assertEqual(len(tracks(f)['contacts']),count)
 def test_ball(self):
  with tempfile.TemporaryDirectory() as td:
   p=stock(Path(td)/'path')
   r=simulate(p)
   self.assertAlmostEqual(r['removed'],19.14159,delta=.25)
   self.assertLess(simulate(dict(p,tool='ball'))['removed'],r['removed'])
   with self.assertRaises(ValueError):simulate(dict(p,target=r['grid'],tool='ball',tolerance=.01))
if __name__=='__main__':unittest.main()
