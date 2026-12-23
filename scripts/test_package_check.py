from io import BytesIO
import unittest
from zipfile import ZipFile
from package_check import verify


class PackageTest(unittest.TestCase):
    def test_archive(self):
        for prefix in ["cad-requirements/", "", "cad-requirements/../"]:
            data = BytesIO()
            with ZipFile(data,"w") as archive:
                for name in ["VERSION","SKILL.md","references/manual.md","scripts/manual_cad.py"]:
                    archive.writestr(prefix+name,"demo")
            if prefix=="cad-requirements/":
                self.assertEqual(verify(data),"demo")
            else:
                with self.assertRaises(ValueError):
                    verify(data)
