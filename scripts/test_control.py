import unittest
from control79 import replay,mill
from test_axis import demo

def profile(n=5):
    p=demo(n)
    for a,k in zip(p['axes'],'AB'):a['letter']=k
    return dict(p,letters='XYZAB'[:n],start=p['path'][0]['q'],accel=[100]*n,cycle_s=.001)

def program(n=5):
    return 'G21 G90 G93\nS600 M3\nG1 Z-2 F60\nX2 A12 '+('B10' if n==5 else '')+' F60\nM5\nM30'

class Control(unittest.TestCase):
    def test_limits(self):
        for bad in ['G2','M6','G68.2','G20','G90G91','G1X4','G0X21','G0X2X3','G0X#1','G0C1','G0 X3 (','G0X1E5','G0 X1 M428','G0X1 G80']:
            with self.subTest(bad=bad),self.assertRaises(ValueError):replay(bad+'\nM30',profile())
    def test_modal(self):
        r=replay('N10G91 G0 X1\nG90 X2 ;end\nM2',profile())
        self.assertEqual([x['q'][0] for x in r['path']],[-2,-1,2])
    def test_dynamics(self):
        for n in [4,5]:
            r,s=mill(program(n),profile(n))
            self.assertGreater(s['removed_mm3'],0)
            last=0
            for row in r['path'][1:]:
                dt=row['t']-last;last=row['t']
                self.assertAlmostEqual(dt*1000,round(dt*1000))
                self.assertGreaterEqual(dt,1)
                self.assertLessEqual(max(row['peak']),50)
                self.assertLessEqual(max(row['peak'])/row['ramp_s'],100.00001)
    def test_inverse(self):
        with self.assertRaises(ValueError):replay(program().replace('B10 F60','B10'),profile())
    def test_feed(self):
        r=replay('G94 S100M3\nG1X-1F60\nM30',profile())
        self.assertEqual(r['path'][1]['requested_s'],1)
    def test_tcp(self):
        p=dict(profile(),letters='XYZAC',profile='linuxcnc-xyzac-demo')
        with self.assertRaises(ValueError):mill('M428\nG0X0\nM429\nM30',p)
    def test_servo(self):
        from control79 import cycles,feedback
        r=replay('G0 X-1\nM2',profile())
        rows=list(cycles(r,.001))
        self.assertEqual(len(rows),201)
        self.assertAlmostEqual(rows[50][0],-1.875)
        self.assertAlmostEqual(rows[100][0],-1.5)
        self.assertEqual(feedback(r,.001,rows,[.01]*5),[0]*5)
        with self.assertRaises(ValueError):feedback(r,.001,rows[:-1],[.01]*5)
        rows[60][3]=.1
        with self.assertRaises(ValueError):feedback(r,.001,rows,[.01]*5)
    def test_end(self):
        for text in ('G0X0','G0X0\nM30\nG0X2'):
            with self.assertRaises(ValueError):replay(text,profile())
