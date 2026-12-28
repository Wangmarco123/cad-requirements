import json
from pathlib import Path
import unittest
from precision import audit, check


def issue(kind, raw, text, allow=False):
    return check(dict(类别=kind, 原值=raw, 显示=text, 允许取整=allow))


class PrecisionTests(unittest.TestCase):
    def test_elevations(self):
        for raw, good, bad in [('0','±0.000','0.000'), ('2400','2.400','+2.400'),
                               ('-350','−0.350','-.350'), ('31000/18','1.722','1722')]:
            self.assertIsNone(issue('建筑标高', raw, good))
            self.assertTrue(issue('建筑标高', raw, bad))
        self.assertTrue(issue('结构标高', '2400', '2.40'))
        self.assertTrue(issue('建筑标高', '0.1', '±0.000'))

    def test_options(self):
        for kind in ['暖通标高','总图标高','给排水标高']:
            for label in ['2.40','2.400']:
                self.assertIsNone(issue(kind, '2400', label))
            self.assertTrue(issue(kind, '2400', '2.4'))

    def test_precision_loss(self):
        self.assertTrue(issue('一般尺寸','31/2','16'))
        self.assertIsNone(issue('一般尺寸','31/2','16',True))
        self.assertTrue(issue('等式','31/2','16',True))
        self.assertTrue(issue('一般尺寸','0.1','0',True))
        self.assertTrue(issue('一般尺寸','31/2','≈16',True))
        self.assertIsNone(issue('一般尺寸','0.25','0.25'))

    def test_significant_digits(self):
        for a,b in [('+0.010','+0.01'), ('002','2'), ('0.004%','0%'), ('K2+100','2100')]:
            self.assertTrue(issue('保真',a,b))
            self.assertIsNone(issue('保真',a,a))

    def test_input(self):
        self.assertRaises(ValueError,audit,[])
        self.assertEqual(len(audit([None,{},dict(位置='a',类别='等式',原值='1/0',显示='0')])),3)

    def test_manual(self):
        ref = Path(__file__).resolve().parents[1] / 'references'
        doc = (ref/'尺寸与精度.md').read_text('utf8')
        self.assertFalse(audit(json.loads(doc.split('    [')[1].split('    ]')[0].join(['[',']']))))
        pages = [p for i in range(1,13) for p in ref.glob(f'{i:02}-*.md')]
        self.assertEqual(len(pages),12)
        for page in pages:
            self.assertIn('尺寸与精度.md',page.read_text('utf8'))
