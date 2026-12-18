import unittest
from engine import compatible, plans

def stock(i, company, qty, reserve, hours, status='verified'):
    return dict(id=i,company=company,part='X',qty=qty,reserve=reserve,hours=hours,status=status,price=100,delivery=10,consent=True,safe_hours=10,specs={'model':'X'})

class EngineTests(unittest.TestCase):
    def test_mismatch(self):
        self.assertFalse(compatible({'model':'X'},{'model':'Y'})['eligible'])
    def test_unknown(self):
        self.assertFalse(compatible({'model':'X','size':5},{'model':'X'})['eligible'])
    def test_chain_and_direct(self):
        p=plans([stock(1,'B',1,1,1),stock(2,'C',4,1,5)],'X','A',100)['plans']
        self.assertEqual({x['kind'] for x in p},{'direct','conditional chain'})
    def test_unsafe_replacement(self):
        p=plans([stock(1,'B',1,1,1),stock(2,'C',4,1,15)],'X','A',100)['plans']
        self.assertEqual([x['kind'] for x in p],['direct'])
    def test_hidden(self):
        p=plans([stock(1,'B',1,0,1,'potential')],'X','A',100)
        self.assertFalse(p['plans']); self.assertEqual(len(p['hidden']),1)
    def test_excluded(self):
        self.assertFalse(plans([stock(1,'B',2,0,1)],'X','A',100,[1])['plans'])
