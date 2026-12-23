import unittest

import ezdxf
from outline import inventory, mask


class OutlineTests(unittest.TestCase):
    def test_outline(self):
        doc = ezdxf.new(units=4)
        model = doc.modelspace()
        box = model.add_lwpolyline([(0,0),(8,0),(8,8),(0,8)], close=True)
        hole = model.add_circle((4,4), 1)
        spec = dict(size=[15,15], origin=[-3,-3], mm_pixel=1,
                    outer=[box.dxf.handle], holes=[hole.dxf.handle])
        image = mask(doc, spec)
        self.assertEqual(image.getpixel((7,7)), 0)
        self.assertEqual(image.getpixel((4,4)), 255)
        with self.assertRaises(ValueError):
            mask(doc, dict(spec, origin=[0,0]))
        box.closed = False
        with self.assertRaises(ValueError):
            mask(doc, spec)

    def test_override(self):
        doc = ezdxf.new(units=4)
        model = doc.modelspace()
        model.add_linear_dim(base=(0,3), p1=(0,0), p2=(9,0), text="10")
        model.add_linear_dim(base=(0,5), p1=(0,0), p2=(9,0))
        a,b = inventory(doc)["尺寸"]
        self.assertEqual(a["几何量距"], 9)
        self.assertTrue(a["人工复核"])
        self.assertFalse(b["人工复核"])
        doc.units = 1
        with self.assertRaises(ValueError):
            inventory(doc)


if __name__ == "__main__":
    unittest.main()
