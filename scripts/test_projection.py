import unittest
import ezdxf
import pymupdf
from projection import outlines, paper


class Projection(unittest.TestCase):
    def setUp(self):
        self.d = ezdxf.new()
        self.m = self.d.modelspace()
        self.p = dict(layers=["0"], tol=.002, contacts=[], layout="Layout1",
                      size=[500, 300], scales=[2], segments=[[20, 20, 120, 20, 50, 2]])

    def test_arc_gap(self):
        self.m.add_arc((0,0), 10, 0, 180)
        e = self.m.add_line((-10,0),(10,0))
        self.assertEqual(outlines(self.d,self.p), [])
        e.dxf.end = (9.9,0)
        self.assertEqual(len(outlines(self.d,self.p)), 2)
        e.dxf.invisible = 1
        self.assertEqual(len(outlines(self.d,self.p)), 2)

    def test_floating(self):
        a = self.m.add_circle((0,0), 4)
        b = self.m.add_circle((10,0), 3)
        self.p["contacts"] = [[a.dxf.handle,b.dxf.handle]]
        self.assertEqual(len(outlines(self.d,self.p)), 1)
        b.dxf.center = (7,0)
        self.assertEqual(outlines(self.d,self.p), [])
        b.dxf.invisible = 1
        self.assertTrue(outlines(self.d,self.p))

    def test_duplicate(self):
        for i in range(2):
            self.m.add_line((0,0),(20,0))
        self.assertEqual(len(outlines(self.d,self.p)), 4)

    def test_section(self):
        from projection import sections
        h = self.m.add_hatch()
        h.paths.add_polyline_path([(0,0),(20,0),(20,20),(0,20)])
        h.paths.add_polyline_path([(5,5),(15,5),(15,15),(5,15)], flags=0)
        a,b = [[8,8,10,10]], [[1,1,3,3]]
        self.assertEqual(sections(self.d,[(h.dxf.handle,a,b)]), [])
        self.assertEqual(len(sections(self.d,[(h.dxf.handle,b,a)])), 2)
        h.paths[0].is_closed = False
        self.assertTrue(sections(self.d,[(h.dxf.handle,a,b)]))

    def test_print(self):
        lay = self.d.layout()
        lay.page_setup(size=(500,300),margins=(0,0,0,0))
        v = lay.add_viewport(center=(250,150),size=(400,200),view_center_point=(0,0),view_height=100)
        k = 72/25.4
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=500*k,height=300*k)
            page.draw_line((20*k,21*k),(120*k,21*k))
            self.assertTrue(paper(self.d,page,self.p))
            page.draw_line((120*k,20*k),(20*k,20*k))
            self.assertEqual(paper(self.d,page,self.p), [])
            v.dxf.view_height = 110
            self.assertTrue(paper(self.d,page,self.p))
            v.dxf.view_height = 100
            lay.dxf_layout.dxf.standard_scale_type = 0
            self.assertTrue(paper(self.d,page,self.p))
            lay.dxf_layout.dxf.standard_scale_type = 16
            self.p["size"] = [300,500]
            self.assertEqual(len(paper(self.d,page,self.p)),2)


if __name__ == "__main__":
    unittest.main()
