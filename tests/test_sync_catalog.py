"""Zero-dependency tests of catalog merges, no live API calls."""
import copy
import io
import json
import unittest
from unittest.mock import patch
from sync_catalog import merge_catalog, sync

class CatalogMergeTest(unittest.TestCase):
    def setUp(self):
        self.old={'schema':1,'games':[
            {'id':'a','priority':'Worth Trying','title':'Old title','tags':['old']},
            {'id':'b','priority':'Maybe Someday'},
            {'id':'c','priority':'Unranked'},
            {'id':'d','priority':'Probably Not Interested'},
        ]}
        self.new={'schema':1,'games':[
            {'id':'a','priority':'Unranked','title':'New title','tags':['new']},
            {'id':'b','priority':'Should Definitely Play'},
            {'id':'c','priority':'Unranked'},
            {'id':'e','priority':'Unranked'},
        ]}
    def assertMerged(self,merged):
        byid={g['id']:g for g in merged['games']}
        self.assertEqual(byid['a']['priority'],'Worth Trying')
        self.assertEqual(byid['a']['title'],'New title')
        self.assertEqual(byid['a']['tags'],['new'])
        self.assertEqual(byid['b']['priority'],'Should Definitely Play')
        self.assertEqual(byid['c']['priority'],'Unranked')
        self.assertEqual(byid['d']['priority'],'Probably Not Interested')
        self.assertEqual(byid['e']['priority'],'Unranked')
    def test_merge(self):
        old_copy,new_copy=copy.deepcopy(self.old),copy.deepcopy(self.new)
        merged,added=merge_catalog(self.old,self.new)
        self.assertEqual(added,1)
        self.assertMerged(merged)
        self.assertEqual(self.old,old_copy)
        self.assertEqual(self.new,new_copy)
        again,added_again=merge_catalog(merged,self.new)
        self.assertEqual(added_again,0)
        self.assertEqual(again,merged)
    def test_sync_uses_merge_and_keeps_progress(self):
        progress={'a':{'status':'Finished','date':'2026-12-27'}}
        live={'schema':1,'catalog':self.old,'revision':7,'progress':progress,'claims':[{'id':'c1'}]}
        sent=[]
        def fake_urlopen(req,timeout=15):
            if isinstance(req,str):
                self.assertEqual(req,'https://example.test/api/state')
                return io.BytesIO(json.dumps(live).encode())
            self.assertEqual(req.get_method(),'PUT')
            sent.append(json.loads(req.data))
            return io.BytesIO(b'{}')
        with patch('urllib.request.urlopen',side_effect=fake_urlopen):
            self.assertEqual(sync('https://example.test',self.new),1)
        self.assertEqual(len(sent),1)
        self.assertMerged(sent[0]['catalog'])
        self.assertEqual(sent[0]['progress'],progress)
        self.assertEqual(sent[0]['claims'],live['claims'])
        self.assertEqual(sent[0]['revision'],7)

    def test_non_pc_evidence_survives_omitted_import_and_retires_pc(self):
        def row(title,date='2026-12-27'):
            return {'title':title,'service':'Epic','reason':'No PC-installable asset in Legendary entitlement list','checked':date}
        self.old['non_pc_claims']=[row('Phone Game'),row('Newly PC')]
        self.new['games'].append({'id':'pc','title':'NEWLY PC!','priority':'Unranked'})
        merged,added=merge_catalog(self.old,self.new)
        self.assertEqual(added,2)
        self.assertEqual(merged['non_pc_claims'],[row('Phone Game')])
        self.new['non_pc_claims']=[row('PHONE GAME!','2026-12-28'),row('Other App')]
        merged,added=merge_catalog(self.old,self.new)
        self.assertEqual(merged['non_pc_claims'],[row('PHONE GAME!','2026-12-28'),row('Other App')])
        self.assertEqual(len(self.old['non_pc_claims']),2)
        self.assertEqual(len(self.new['games']),5)
        again,_=merge_catalog(merged,self.new)
        self.assertEqual(again,merged)

    def test_non_pc_sync_omitted_import_keeps_evidence(self):
        rows=[{'title':'Phone Game','service':'Epic','reason':'Confirmed non-standalone add-on','checked':'2026-12-27'}]
        self.old['non_pc_claims']=rows
        live={'schema':1,'catalog':self.old,'revision':1,'progress':{'a':{'status':'Backlog','date':'2026-12-27'}},'claims':[]}
        sent=[]
        def fake_urlopen(req,timeout=15):
            if isinstance(req,str):return io.BytesIO(json.dumps(live).encode())
            sent.append(json.loads(req.data));return io.BytesIO(b'{}')
        with patch('urllib.request.urlopen',side_effect=fake_urlopen):
            self.assertEqual(sync('https://example.test',self.new),1)
        self.assertEqual(sent[0]['catalog']['non_pc_claims'],rows)
        self.assertEqual(sent[0]['progress'],live['progress'])

if __name__=='__main__':
    unittest.main()
