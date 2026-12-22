import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from gear_sheet import sheet, FORMATS


class Sheets(unittest.TestCase):
    def test_formats(self):
        with TemporaryDirectory() as t:
            for k in FORMATS:
                p=Path(t)/(k+".dxf")
                sheet(k,[12]*4,[90,40],p)
                with self.assertRaises(FileExistsError):
                    sheet(k,[12]*4,[90,40],p)
                with self.assertRaises(ValueError):
                    sheet(k,[12]*4,[950,40],p)
