import unittest
import tempfile
from pathlib import Path
import ezdxf
from spur_views import draw, verify, interfaces, radii


class TestViews(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as w:
            f = Path(w)/'sample.dxf'
            spec = (3, 24, 78, 64.5, 26, 32)
            draw(f, *spec)
            verify(f, *spec)
            for kind in ('CIRCLE','LINE','HATCH'):
                doc = ezdxf.readfile(f)
                doc.modelspace().query(kind)[0].translate(0, .1, 0)
                g = f.with_name(kind+'.dxf')
                doc.saveas(g)
                with self.assertRaises(ValueError):
                    verify(g, *spec)

    def test_bad_data(self):
        for d in (0, 80, float('nan')):
            with self.assertRaises(ValueError):
                radii(3, 24, 78, 64.5, d, 32)
        with self.assertRaises(ValueError):
            interfaces(32, 28, 26, 3, 70, (0,10,90), (9,12,60))

    def test_overlap(self):
        for x in (9,10,11):
            result = interfaces(32, 28, 26, 1, 70, (0,10,90), (x,12,60))
            self.assertEqual(result['review'], x <= 10)
            self.assertEqual(result['width_minus_seat'], 4)
            self.assertEqual(result['radial_gap'], -5)


if __name__ == '__main__':
    unittest.main()
