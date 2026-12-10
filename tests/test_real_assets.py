"""Heavy recording checks are opt-in so normal CI uses synthetic fixtures only."""
import json
import os
import unittest
from tools.check_real_demo import ROOT, check, missing_assets


class RealAssetTests(unittest.TestCase):
    def test_real_demos(self):
        if os.environ.get('ASMR_REAL_ASSETS') != '1':
            self.skipTest('real recordings are opt-in: set ASMR_REAL_ASSETS=1')
        missing = missing_assets()
        if missing:
            self.skipTest('real assets missing: ' + ', '.join(missing))
        report = check()
        (ROOT / 'examples/out/real-demo-check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        self.assertEqual(report['status'], 'passed')


if __name__ == '__main__':
    unittest.main()
