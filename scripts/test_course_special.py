import unittest
from course_drive import audit


class SpecialDrive(unittest.TestCase):
    def setUp(self):
        self.w = dict(type='worm', starts=2, wheelTeeth=40, q=10, axialModule=2,
                      shaftAngle=90, wormDriver=True, standard_external=True, basis='合成', eta=.8)
        self.b = dict(type='bevel90', straight=True, outerModule=2, teeth=[30,40],
                      shaftAngle=90, standard_external=True, basis='合成', eta=.96)

    def run_stage(self, s):
        return audit(dict(stages=[s], shafts=[dict(name=n, eta=1) for n in 'AB'],
                          revision='A', source='合成', v=1, D=200, F=100, rpm=1000,
                          rated=3, speedTolerance=.05))

    def test_worm(self):
        r = self.run_stage(self.w)
        v = r['values']
        self.assertEqual((v['ratio'], v['center.0'], v['d1.0'], v['B.rpm']), (20,50,20,50))
        self.assertAlmostEqual(v['leadAngle.0'],11.30993247)
        self.assertIn('assembly 缺件或版本不符',r['issues'])

    def test_bevel(self):
        v = self.run_stage(self.b)['values']
        self.assertNotIn('center.0',v)
        self.assertEqual((v['coneDistance.0'],v['B.rpm']), (50,750))
        self.assertAlmostEqual(v['delta1.0'],36.86989765)
        self.assertAlmostEqual(v['delta2.0'],53.13010235)

    def test_reject(self):
        for s, updates in [(self.b,dict(straight=False)),(self.b,dict(shaftAngle=89)),
                           (self.w,dict(q=0)),(self.w,dict(starts=True)),(self.w,dict(ratio=20)),
                           (self.w,dict(wormDriver=False)),(self.w,dict(standard_external=False))]:
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.run_stage(s | updates)
