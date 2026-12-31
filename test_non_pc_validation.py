"""Non-PC evidence validation tests; no server/network needed."""
import unittest
from app import valid,valid_non_pc
class NonPcValidationTest(unittest.TestCase):
    def setUp(self):
        self.row={'title':'Example','service':'Epic','reason':'No PC-installable asset in Legendary entitlement list','checked':'2026-12-27'}
    def test_optional_catalog_field(self):
        state={'schema':1,'catalog':{'schema':1,'games':[]},'progress':{}}
        self.assertTrue(valid(state))
        state['catalog']['non_pc_claims']=[self.row]
        self.assertTrue(valid(state))
        state['catalog']['non_pc_claims']=None
        self.assertFalse(valid(state))
    def test_bounded_fields(self):
        self.assertTrue(valid_non_pc([self.row,{**self.row,'reason':'Confirmed in-game cosmetic bundle'}]))
        for patch in [{'service':'Steam'},{'reason':''},{'reason':'x'*501},{'title':' '},{'title':'x'*501},{'checked':'today'},{'extra':'secret'}]:
            with self.subTest(patch=patch):
                self.assertFalse(valid_non_pc([{**self.row,**patch}]))
        self.assertFalse(valid_non_pc([self.row]*2001))
if __name__=='__main__':unittest.main()
