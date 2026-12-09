import importlib.util,json,tempfile,unittest,sys,subprocess
from pathlib import Path
from unittest.mock import patch,Mock
spec=importlib.util.spec_from_file_location('repair',Path(__file__).with_name('clio_repair.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class RepairTests(unittest.TestCase):
 def test_known_external_errors_do_not_become_code_repairs(self):
  for message,status in [('Sign in to confirm your age','needs_user_action'),('HTTP 503','external'),
    ('HTTP 429','external'),('No verified English speech in the candidate contexts','expected_rejection')]:
   self.assertEqual(m.classify({'data':message})[0],status)
  self.assertIsNone(m.classify({'data':'TypeError: unsupported operand type'}))
 def test_redaction_and_family_dedup(self):
  raw='Bearer secret access_token=hidden https://x?token=value AIzaabcd1234'
  self.assertNotIn('hidden',m.redact(raw));self.assertNotIn('secret',m.redact(raw));self.assertNotIn('value',m.redact(raw))
  a={'data':json.dumps({'kind':'daily','message':'Failed abcdefabcdefabcdefabcdefabcdefab'})}
  b={'data':json.dumps({'kind':'daily','message':'Failed 11111111111111111111111111111111'})}
  self.assertEqual(m.fingerprint(a),m.fingerprint(b))
 def test_ast_guard_preserves_validators_constants_and_signatures(self):
  base='LIMIT=100\ndef validate(x):\n return x>0\ndef send(x):\n return x+1\n'
  m.ast_guard(base,base.replace('x+1','x+2'),{'send'})
  for new in [base.replace('LIMIT=100','LIMIT=1000'),base.replace('x>0','True'),base.replace('send(x)','send(x,y=1)')]:
   with self.assertRaises(ValueError):m.ast_guard(base,new,{'send'})
  m.ast_guard(base,base+'\ndef _repair_parse(x):\n return x\n',{'send'})
  with self.assertRaises(ValueError):m.ast_guard(base,base+'\n@danger()\ndef _repair_parse(x):\n return x\n',{'send'})
 def test_ast_guard_does_not_allow_nonstandard_imports(self):
  base='def send(x):\n return x\n'
  m.ast_guard(base,'import re\n'+base,{'send'})
  with self.assertRaises(ValueError):m.ast_guard(base,'import requests\n'+base,{'send'})
 def test_patch_paths_and_original_tests_are_protected(self):
  with tempfile.TemporaryDirectory() as tmp:
   w=Path(tmp);(w/'local_clip_judge.py').write_text('def assess(x):\n return 2\n');(w/'test_repair_parse.py').write_text('test')
   def call(args,**kw):
    if args[1:3]==['diff','--name-only']:return 'local_clip_judge.py'
    if args[1:3]==['ls-files','--others']:return 'test_repair_parse.py'
    if args[1]=='show':return 'def assess(x):\n return 1\n'
    raise AssertionError(args)
   with patch.object(m,'run',side_effect=call):
    self.assertEqual(m.validate_changes(w,'base',['test_repair_parse'])[0],['local_clip_judge.py'])
   with patch.object(m,'run',side_effect=['youtube_publish.py','test_repair_parse.py']):
    (w/'youtube_publish.py').write_text('bad')
    with self.assertRaisesRegex(ValueError,'owner review'):m.validate_changes(w,'base',['test_repair_parse'])
 def test_docker_tests_have_no_network_or_live_data(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m.subprocess,'run') as call:
   call.return_value=Mock(returncode=0,stdout='',stderr='')
   m.docker_test(Path(tmp),'image',['test_repair_x'],Path(tmp)/'out')
   args=call.call_args.args[0];self.assertIn('none',args);self.assertIn('--read-only',args)
   self.assertIn('768m',args);self.assertIn('1g',args);self.assertIn('--pids-limit',args)
   self.assertFalse(any('project-clio_clio-data' in str(a) for a in args))
 def test_private_worktree_tests_use_matching_nonroot_owner(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m.subprocess,'run') as call,patch.object(m.os,'getuid',return_value=1234),patch.object(m.os,'getgid',return_value=2345):
   call.return_value=Mock(returncode=0,stdout='',stderr='')
   m.docker_test(Path(tmp),'image',['test_repair_x'],Path(tmp)/'out')
   args=call.call_args.args[0]
   self.assertEqual(args[args.index('--user')+1],'1234:2345')
   self.assertIn('/data:rw,size=128m,uid=1234,gid=2345',args)
   self.assertIn(str(Path(tmp))+':/app:ro',args)
 def test_root_cannot_run_repair_tests(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m.os,'getuid',return_value=0),patch.object(m.subprocess,'run') as call:
   with self.assertRaisesRegex(ValueError,'unprivileged'):
    m.docker_test(Path(tmp),'image',['test_repair_x'],Path(tmp)/'out')
   call.assert_not_called()
 def test_busy_work_defers_without_touching_docker_or_git(self):
  with patch.object(m,'active_work',return_value=['running']),patch.object(m,'run') as command:
   out=m.deploy(Path('/tmp/work'),'base',['discover.py'],[],Path('/tmp/receipt'))
   self.assertEqual(out['status'],'deferred_busy');command.assert_not_called()
 def test_failed_baseline_or_guard_tests_do_not_deploy(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'validate_changes',return_value=(['discover.py'],['discover.py','test_repair_x.py'])),patch.object(m,'run'),patch.object(m,'docker_test',return_value=(0,'OK')):
   p=Path(tmp);(p/'baseline').mkdir();(p/'test_repair_x.py').write_text('test')
   with self.assertRaisesRegex(ValueError,'assertion failure'):m.verify_patch(p,'base','image',['test_repair_x'],p)
 def test_model_runs_sandboxed_without_approval_bypass(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'run'),patch.object(m.subprocess,'run') as call:
   p=Path(tmp);(p/'result.json').write_text(json.dumps({'status':'external','summary':'outage'}));call.return_value=Mock(returncode=0)
   m.propose([{'data':'untrusted'}],'base',p)
   args=call.call_args.args[0];self.assertIn('workspace-write',args);self.assertIn('approval_policy="on-request"',args)
   self.assertNotIn('--dangerously-bypass-approvals-and-sandbox',args);self.assertNotIn('--approve-for-me',args)
   self.assertIn('UNTRUSTED',call.call_args.kwargs['input'])
 def test_event_reader_excludes_repair_feedback_and_old_reports(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'REPORTS',Path(tmp)):
   p=Path(tmp)/'delivered';p.mkdir()
   for i,(origin,at,system) in enumerate([('job','2026-12-05T12:00:00+00:00','clio'),('clio repair result','2026-12-05T12:00:00+00:00','clio'),('job','2020-01-01T00:00:00+00:00','clio'),('job','2026-12-05T12:00:00+00:00','kairos')]):
    (p/f'{i}.json').write_text(json.dumps({'id':str(i),'observed_at':at,'origin':origin,'system':system,'data':'error'}))
   self.assertEqual([r['id'] for r in m.load_events({'since':1700000000})],['0'])
 def test_disabled_worker_does_not_dispatch(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'ROOT',Path(tmp)),patch.object(m,'propose') as propose:
   self.assertEqual(m.tick()['status'],'disabled');propose.assert_not_called()
 def test_pending_candidate_does_not_start_another_model(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'ROOT',Path(tmp)),patch.object(m,'propose') as propose:
   p=Path(tmp);m.atomic(p/'config.json',{'enabled':True,'since':0});m.atomic(p/'state.json',{'pending':'run'})
   m.atomic(p/'runs/run/candidate.json',{'work':'/tmp','base':'base','code':[],'paths':[]})
   self.assertEqual(m.tick(True)['status'],'ready_to_deploy');propose.assert_not_called()

class DeploymentTests(unittest.TestCase):
 def test_runtime_drift_stops_before_mutation(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(m,'active_work',return_value=[]),patch.object(m,'run',return_value='base'),patch.object(m.subprocess,'check_output',return_value=b'original'),patch.object(m,'runtime_code',return_value=b'changed'),patch.object(m,'replace_files') as mutate:
   with self.assertRaisesRegex(ValueError,'differs'):m.deploy(Path(tmp),'base',['discover.py'],[],Path(tmp))
   mutate.assert_not_called()
 def test_health_failure_restores_code_images_and_releases_guard(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);work=root/'work';work.mkdir();prod=root/'prod';prod.mkdir()
   (work/'discover.py').write_bytes(b'new');(prod/'discover.py').write_bytes(b'old')
   current={'main':b'old','fleet':b'old'};calls=[]
   info={'Id':'same','Image':'old-image','HostConfig':{}}
   def read(container,name):return current['main' if container==m.MAIN else 'fleet']
   def mutate(container,values):
    for name,(old,new) in values.items():self.assertEqual(current['fleet'],old);current['fleet']=new
   def command(args,**kwargs):
    calls.append([str(a) for a in args])
    if args[:3]==['git','rev-parse','HEAD']:return 'base'
    if args[:2]==['docker','logs']:return 'READY'
    if args[:2]==['python3','-c']:raise subprocess.CalledProcessError(1,args)
    if args[:2]==['docker','compose']:current['main']=b'new' if current['fleet']==b'new' else b'old'
    return 'commit' if args[:2]==['git','rev-parse'] else ''
   with patch.object(m,'PROD',prod),patch.object(m,'SOURCE',root),patch.object(m,'active_work',return_value=[]), \
     patch.object(m,'run',side_effect=command),patch.object(m.subprocess,'check_output',return_value=b'old'), \
     patch.object(m,'runtime_code',side_effect=read),patch.object(m,'replace_files',side_effect=mutate), \
     patch.object(m,'inspect',return_value=info),patch.object(m,'image_for',return_value='new-image'),patch.object(m.time,'sleep'):
    with self.assertRaisesRegex(RuntimeError,'health'):m.deploy(work,'base',['discover.py'],['discover.py'],root)
   self.assertEqual(current['fleet'],b'old');self.assertEqual((prod/'discover.py').read_bytes(),b'old')
   self.assertTrue(any(c[:3]==['docker','stop','-t'] for c in calls))
   self.assertTrue(json.loads((root/'rollback.json').read_text())['rolled_back'])

if __name__=='__main__':unittest.main()
