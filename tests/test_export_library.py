"""Synthetic local-cache fixtures; never read an actual user library."""
import json
import pathlib
import tempfile
import unittest
from export_library import catalog
class ExportTest(unittest.TestCase):
    def test_partial_provider_and_explicit_steam_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            self.assertEqual(catalog(root)['games'],[])
            cache=root/'.config/heroic/store_cache'
            cache.mkdir(parents=True)
            (cache/'legendary_library.json').write_text(json.dumps({'library':[{'app_name':'demo-id','runner':'legendary','title':'Invented Game','is_installed':False}]}))
            games=catalog(root)['games']
            self.assertEqual(len(games),1)
            self.assertEqual(games[0]['store'],'Epic')
            steam=root/'steam.synthetic.json'
            steam.write_text(json.dumps({'games':[{'appid':999999,'name':'Synthetic Steam title','playtime_forever_minutes':61}]}))
            games=catalog(root,steam)['games']
            self.assertEqual(len(games),2)
            self.assertEqual(games[1]['playtime'],61)
