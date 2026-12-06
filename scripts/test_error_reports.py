import importlib.util,json,tempfile,unittest,sys,types
from unittest.mock import patch
from pathlib import Path
spec=importlib.util.spec_from_file_location('reporter',Path(__file__).with_name('error_reports.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Reports(unittest.TestCase):
 def test_redaction(self):
  raw='Bearer abc.def access_token=secret https://user:pass@site/x?token=secret&x=y sk-secret'
  out=m.redact(raw)
  for secret in ('abc.def','secret','user:pass'):self.assertNotIn(secret,out)
 def test_durable_outbox_dedup_and_baseline(self):
  with tempfile.TemporaryDirectory() as d:
   m.ROOT=Path(d);state={};e=m.event('clio','job',{'error':'failed'})
   m.queue(state,[e,e]);self.assertEqual(len(list((m.ROOT/'outbox').glob('*.json'))),1)
   self.assertEqual(json.loads(next((m.ROOT/'outbox').glob('*.json')).read_text())['data'],e[1]['data'])
   m.queue(state,[m.event('clio','old',{'error':'historical'})],baseline=True)
   self.assertEqual(len(list((m.ROOT/'outbox').glob('*.json'))),1)
 def test_occurrences_distinct(self):
  self.assertNotEqual(m.event('clio','log',{'line':'error','occurrence':1})[0],m.event('clio','log',{'line':'error','occurrence':2})[0])
 def test_whitelist(self):
  scope={};exec(m.SCAN.split('paths=')[0],scope)
  scope['walk']({'state':'failed','message':'bad','session':{'secret':'hidden'},'credentials':{'error':'private'}},'test')
  self.assertNotIn('hidden',json.dumps(scope['out']));self.assertNotIn('private',json.dumps(scope['out']))
 def test_busy_delivery_retains_outbox_and_ack_reconciliation(self):
  with tempfile.TemporaryDirectory() as d:
   m.ROOT=Path(d);e=m.event('clio','test',{'error':'test'});m.queue({},[e])
   calls=[]
   class Client:
    prior=False
    def __init__(self,*a):pass
    def request(self,method,args):
     calls.append(method)
     if method=='thread/read':
      marker='error-report-batch:'+m.hashlib.sha256(e[0].encode()).hexdigest()
      return {'thread':{'status':{'type':'active'},'turns':[{'text':marker}] if self.prior else []}}
     return {}
   with patch.dict(sys.modules,{'native_history':types.SimpleNamespace(NativeClient=Client)}):
    self.assertEqual(m.deliver('clio'),0)
    self.assertEqual(len(list((m.ROOT/'outbox').glob('*.json'))),1)
    Client.prior=True
    self.assertEqual(m.deliver('clio'),1)
    self.assertNotIn('turn/start',calls)
    self.assertEqual(len(list((m.ROOT/'delivered').glob('*.json'))),1)
 def test_outage_preserves_durable_reports(self):
  with tempfile.TemporaryDirectory() as d:
   m.ROOT=Path(d);m.queue({},[m.event('clio','test',{'error':'test'})])
   class Broken:
    def __init__(self,*a):raise ConnectionError('offline')
   with patch.dict(sys.modules,{'native_history':types.SimpleNamespace(NativeClient=Broken)}):
    with self.assertRaises(ConnectionError):m.deliver('clio')
   self.assertEqual(len(list((m.ROOT/'outbox').glob('*.json'))),1)
if __name__=='__main__':unittest.main()
