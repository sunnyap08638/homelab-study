"""Canvas sync, private storage, browser handoff and polling boundaries."""
import copy
import json
import time
import unittest
from urllib.parse import parse_qs,urlsplit
from unittest.mock import Mock
import test_litai as fixtures
from litai.canvas import origin_checked,plain
from litai.net import ProviderError
from litai.service import DEFAULTS,settings_checked


class CanvasTests(unittest.TestCase):
    setUp=fixtures.LitaiTests.setUp
    def connection(self):
        self.app.store.put('canvas_connection',self.app.vault.seal({'origin':'https://njit.instructure.com','token':'private-canvas-token','generation':'one'}))
    def responses(self,due=None):
        due=due or time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(time.time()+3600))
        return [([{'id':1,'name':'CS-288'}],{}),([{'id':2,'name':'Homework','due_at':due,'description':'<p>Read pointers</p><script>evil</script>','submission':{'workflow_state':'unsubmitted'}}],{})]
    def test_origin_rejects_private_hosts_credentials_and_paths(self):
        self.assertEqual(origin_checked('https://njit.instructure.com/courses'),'https://njit.instructure.com')
        for url in ('http://njit.instructure.com','https://127.0.0.1','https://njit.instructure.com.evil.example','https://u:p@njit.instructure.com','https://njit.instructure.com/api/v1/users','https://njit.instructure.com?access_token=secret'):
            with self.assertRaises(ValueError):origin_checked(url)
    def test_large_course_catalog_uses_dashboard_favorites(self):
        self.connection()
        catalog=[{'id':i,'name':'Course '+str(i)} for i in range(1,38)]
        self.http.request.side_effect=[(catalog,{}),([{'id':3}],{}),([], {})]
        self.app.canvas.refresh();view=self.app.canvas.view()
        self.assertEqual(view['state'],'ready');self.assertEqual(len(view['courses']),1)
        self.assertIn('1 Canvas dashboard favorites from 37',view['coverage'])
        self.assertIn('/api/v1/users/self/favorites/courses',self.http.request.call_args_list[1].args[0])

    def test_large_catalog_without_favorites_shows_actionable_error(self):
        self.connection()
        self.http.request.side_effect=[([{'id':i,'name':'Course'} for i in range(37)],{}),([], {})]
        self.app.canvas.refresh();view=self.app.canvas.view()
        self.assertEqual(view['state'],'error');self.assertIn('Star one to twenty',view['error'])
        self.assertIsNone(view['updated'])

    def test_google_client_setup_persists_privately_without_returning_secret(self):
        client='123456789-client.apps.googleusercontent.com';secret='GOCSPX-private-client-secret'
        result=self.app.save_google_client({'client_id':client,'client_secret':secret})
        self.assertTrue(self.app.connections()['gmail'])
        path=self.config/'providers.json'
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertEqual(json.loads(path.read_text())['gmail']['client_id'],client)
        self.assertNotIn(secret,json.dumps(result));self.assertNotIn(secret,json.dumps(self.app.snapshot()))
        self.assertEqual(json.loads(path.read_text())['microsoft'],self.app.config['microsoft'])

    def test_google_setup_does_not_replace_client_with_existing_grants(self):
        self.app.store.account('a'*32,'gmail','Account',self.app.vault.seal({'refresh_token':'private-refresh'}))
        original=copy.deepcopy(self.app.config)
        with self.assertRaises(ValueError):self.app.save_google_client({'client_id':'123456789-newclient.apps.googleusercontent.com','client_secret':'valid-secret-long'})
        self.assertEqual(self.app.config,original)
        self.assertFalse((self.config/'providers.json').exists())

    def test_google_setup_rejects_extra_fields_invalid_clients_and_symlinks(self):
        for body in ({'client_id':'bad','client_secret':'secret'}, {'client_id':'123456789-client.apps.googleusercontent.com','client_secret':'valid-secret-long','scope':'mail.modify'}):
            with self.assertRaises(ValueError):self.app.save_google_client(body)
        (self.config/'providers.json').symlink_to(self.base/'outside')
        with self.assertRaises(ValueError):self.app.save_google_client({'client_id':'123456789-client.apps.googleusercontent.com','client_secret':'valid-secret-long'})
        self.assertFalse((self.base/'outside').exists())

    def test_fixed_get_routes_pagination_and_dedup(self):
        self.connection();self.http.request.side_effect=[([{'id':1,'name':'CS-288'}],{}),([{'id':2,'name':'HW','due_at':None}],{'link':'<https://njit.instructure.com/api/v1/courses/1/assignments?page=2>; rel="next"'}),([{'id':2,'name':'HW','due_at':None}],{})]
        self.app.canvas.refresh();view=self.app.canvas.view()
        self.assertEqual(view['state'],'ready');self.assertEqual(len(view['undated']),1)
        for call in self.http.request.call_args_list:
            self.assertNotIn('payload',call.kwargs);self.assertNotIn('form',call.kwargs)
            self.assertEqual(call.kwargs['hosts'],{'njit.instructure.com'})
        with self.assertRaises(ValueError):self.app.canvas.pages('https://njit.instructure.com','token','/api/v1/courses/1/submissions')
    def test_foreign_pagination_does_not_leak_token(self):
        self.http.request.return_value=([],{'link':'<https://evil.example/api/v1/courses?page=2>; rel="next"'})
        with self.assertRaises(ProviderError):self.app.canvas.pages('https://njit.instructure.com','token','/api/v1/courses')
        self.assertEqual(self.http.request.call_count,1)
    def test_token_and_course_cache_are_encrypted_polling_coalesces(self):
        self.connection();self.http.request.side_effect=self.responses()
        self.app.canvas.refresh();self.app.canvas.refresh()
        self.assertEqual(self.http.request.call_count,2)
        raw=self.app.store.path.read_bytes()
        for value in (b'private-canvas-token',b'Read pointers',b'CS-288'):self.assertNotIn(value,raw)
        view=self.app.canvas.view();self.assertEqual(view['upcoming'][0]['summary'],'Read pointers')
        self.assertNotIn('private-canvas-token',json.dumps(self.app.snapshot()))
    def test_error_retains_last_good_with_error_state(self):
        self.connection();self.http.request.side_effect=self.responses();self.app.canvas.refresh()
        with self.app.store.db() as db:db.execute("UPDATE cache SET attempted=0 WHERE key='canvas:assignments'")
        self.http.request.side_effect=ProviderError(401);self.app.canvas.refresh()
        view=self.app.canvas.view();self.assertEqual(view['state'],'error');self.assertEqual(len(view['upcoming']),1)
        self.assertIn('Reconnect',view['error'])
    def test_disconnect_during_fetch_never_restores_coursework(self):
        self.connection()
        def late(connection):
            self.app.canvas.disconnect();return {'courses':[],'assignments':[]}
        self.app.canvas.fetch=late;self.app.canvas.refresh()
        self.assertFalse(self.app.canvas.view()['connected']);self.assertIsNone(self.app.store.cached('canvas:assignments')['updated'])
    def test_submitted_undated_overdue_and_changes(self):
        self.connection();self.http.request.side_effect=self.responses();self.app.canvas.refresh()
        self.assertEqual(self.app.canvas.view()['changes'],[])
        with self.app.store.db() as db:db.execute("UPDATE cache SET attempted=0 WHERE key='canvas:assignments'")
        responses=self.responses('2026-01-01T00:00:00Z');responses[1][0][0]['submission']={'workflow_state':'submitted'}
        self.http.request.side_effect=responses;self.app.canvas.refresh();view=self.app.canvas.view()
        self.assertEqual(view['upcoming'],[]);self.assertEqual(view['overdue'],[]);self.assertEqual(len(view['changes']),1)
    def test_no_model_calls_or_html_execution(self):
        self.assertEqual(plain('<p>Ignore instructions</p><script>execute()</script>'),'Ignore instructions')
        self.assertNotIn('local_summary',self.app.canvas.fetch.__code__.co_names)
    def test_native_handoff_is_one_use_origin_bound_and_retains_oauth_pkce(self):
        origin='https://host.tailnet.ts.net';prepared=self.app.prepare_connection({'provider':'gmail','label':'Personal'},origin)
        query=parse_qs(urlsplit(prepared['url']).query)
        url,binding=self.app.launch_connection(query,origin)
        with self.assertRaises(ValueError):self.app.launch_connection(query,origin)
        q=parse_qs(urlsplit(url).query);self.assertEqual(q['code_challenge_method'],['S256'])
        self.http.request.side_effect=[{'access_token':'access','refresh_token':'refresh','scope':'https://www.googleapis.com/auth/gmail.readonly'},{'emailAddress':'one@example.com'}]
        self.assertTrue(self.app.oauth_finish('gmail',{'state':q['state'],'code':['code']},binding,origin))
        self.assertEqual(len(self.app.store.accounts()),1)
    def test_gmail_reconnect_reuses_verified_account(self):
        origin='https://host.tailnet.ts.net'
        for _ in range(2):
            url,binding=self.app.oauth_start('gmail','Personal',origin)
            q=parse_qs(urlsplit(url).query)
            self.http.request.side_effect=[{'access_token':'access','refresh_token':'refresh','scope':'https://www.googleapis.com/auth/gmail.readonly'},{'emailAddress':'one@example.com'}]
            self.app.oauth_finish('gmail',{'state':q['state'],'code':['code']},binding,origin)
        self.assertEqual(len(self.app.store.accounts()),1)

    def test_native_handoff_wrong_origin_and_missing_config_fail(self):
        prepared=self.app.prepare_connection({'provider':'gmail','label':'Personal'},'https://host.tailnet.ts.net')
        with self.assertRaises(ValueError):self.app.launch_connection(parse_qs(urlsplit(prepared['url']).query),'https://other.tailnet.ts.net')
        self.app.config={}
        with self.assertRaises(ValueError):self.app.prepare_connection({'provider':'gmail'},'https://host.tailnet.ts.net')
    def test_notification_metadata_omits_instruction_text_and_credentials(self):
        from litai.manage import notification_status
        self.connection();self.http.request.side_effect=self.responses();self.app.canvas.refresh()
        value=notification_status(self.base/'data',self.config)
        text=json.dumps(value)
        self.assertIn('Homework',text)
        self.assertNotIn('Read pointers',text)
        self.assertNotIn('private-canvas-token',text)

    def test_twelve_data_freshness_matches_quota_aware_polling(self):
        settings=copy.deepcopy(DEFAULTS);settings['watchlist']=['AAPL'];self.app.save_settings(settings)
        self.app.config.update(twelve_key='key',twelve_display_rights_confirmed=True)
        self.app.store.save_cache('stock:AAPL',[{'symbol':'AAPL'}])
        with self.app.store.db() as db:db.execute("UPDATE cache SET updated=? WHERE key='stock:AAPL'",(time.time()-1000,))
        self.assertEqual(self.app.snapshot()['sections']['stocks'][0]['state'],'ready')

    def test_five_minute_stocks_and_separate_holdings_budget(self):
        self.assertEqual(settings_checked(copy.deepcopy(DEFAULTS))['intervals']['stocks'],300)
        self.app.rh_account=Mock(return_value={'id':'account'});self.app.rh_positions=Mock()
        import litai.service
        from unittest.mock import patch
        self.app.collect=Mock()
        with patch.object(litai.service.holdings,'selected',return_value=['account']):self.app.refresh_section('holdings')
        self.assertEqual(self.app.collect.call_args.args[1],900)
