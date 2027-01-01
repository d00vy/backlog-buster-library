"""Claim activity only; no live integration or credential use."""
import json
import pathlib
import unittest
from unittest.mock import patch
import claims

ROOT=pathlib.Path(__file__).resolve().parents[1]

class ClaimsTest(unittest.TestCase):
    def test_fixture_and_merge(self):
        rows=json.loads((ROOT/"examples/claim-activity.synthetic.json").read_text())
        normalized=claims.normalize(rows)
        self.assertEqual(len(normalized),2)
        self.assertEqual({x['service'] for x in normalized},{'Epic','Prime Gaming'})
        first,n=claims.merge([],normalized)
        self.assertEqual(n,2)
        again,n=claims.merge(first,normalized)
        self.assertEqual(n,0)
        self.assertEqual(first,again)
    def test_reject_untrusted_origin_forms_before_request(self):
        with patch('urllib.request.build_opener') as opener:
            for url in ['http://example.invalid','https://user:pass@example.invalid','https://example.invalid?x=1','https://example.invalid#frag']:
                with self.assertRaises(ValueError):claims.fetch(url)
            opener.assert_not_called()
if __name__=='__main__':
    unittest.main()
