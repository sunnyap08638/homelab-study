"""Read-only Robinhood, portfolio encryption and daily-briefing privacy boundaries."""
import copy
from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock,patch
from urllib.parse import parse_qs,urlsplit
from cryptography.fernet import Fernet
from litai import Litai
from litai import holdings
from litai.robinhood import Robinhood,READ_TOOLS,equity,crypto_quote,index_quote,import_snapshot
from litai.net import ProviderError

ACCOUNT={'account_number':'123456789','rhs_account_number':'123456789','state':'active','is_default':True,
         'brokerage_account_type':'individual','option_level':'','rhc_account_number':None}
WATCH={'id':'12345678-1234-1234-1234-123456789012','name':'Daily Dashboard','items':[{'symbol':'AAPL','object_type':'instrument'}]}

def quote():
    return {'quote':{'symbol':'AAPL','has_traded':True,'state':'active','last_trade_price':'100',
        'venue_last_trade_time':'2026-11-17T20:59:00Z','last_non_reg_trade_price':'102',
        'venue_last_non_reg_trade_time':'2026-11-18T01:00:00Z','adjusted_previous_close':'98'}}

class RobinhoodTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.config=self.base/'config';self.config.mkdir(mode=0o700)
        (self.config/'token.key').write_bytes(Fernet.generate_key());os.chmod(self.config/'token.key',0o600)
        self.http=Mock();self.app=Litai(self.base/'data',self.config,transport=self.http)

    def test_read_allowlist_rejects_writes_before_any_network_request(self):
        client=Robinhood(self.http,'secret')
        for name in ('place_equity_order','cancel_equity_order','add_to_watchlist','update_trade_approval_setting','arbitrary'):
            with self.assertRaises(ValueError):client.call(name,{})
            with self.assertRaises(ValueError):client.rpc('tools/call',{'name':name,'arguments':{}})
        self.http.request.assert_not_called()
        self.assertIn('get_equity_positions',READ_TOOLS)
        self.assertFalse(any(n.startswith(('place','cancel','update','remove','add')) for n in READ_TOOLS))

    def test_newer_trade_and_adjusted_close_used_without_inventing_market_state(self):
        q=equity(quote());self.assertEqual(q['price'],102)
        self.assertAlmostEqual(q['change'],4)
        self.assertEqual(q['market_status'],'extended-session trade')
        raw=quote();raw['quote']['has_traded']=False
        self.assertIsNone(equity(raw)['price'])
        self.assertIsNone(index_quote({'symbol':'VIX','value':'25','venue_timestamp':'x'})['percent_change'])

    def test_zero_crypto_mark_uses_latest_populated_side(self):
        q=crypto_quote({'symbol':'BTCUSD','mark_price':'0','bid_price':'100','ask_price':'0','open_price':'90',
            'updated_at':'2026-11-17T21:00:00-05:00','bid_time':'2026-11-17T21:00:00-05:00'},'America/New_York')
        self.assertEqual(q['price'],100);self.assertEqual(q['symbol'],'BTC')
        self.assertIn('midnight',q['change_basis'])

    def test_robinhood_oauth_has_pkce_single_use_and_broad_scope_disclosure(self):
        self.http.request.return_value={'client_id':'registered','token_endpoint_auth_method':'none'}
        url,binding=self.app.oauth_start('robinhood','ignored','https://host.tailnet.ts.net')
        q=parse_qs(urlsplit(url).query)
        self.assertEqual(q['scope'],['internal']);self.assertEqual(q['code_challenge_method'],['S256'])
        self.assertNotIn('secret',url)
        with self.assertRaises(ValueError):self.app.oauth_finish('robinhood',{'state':q['state'],'code':['private']},'wrong','https://host.tailnet.ts.net')
        self.assertEqual(self.http.request.call_count,1)
        self.assertIn('not a provider-enforced read-only token',self.app.market_status()['authorization_note'])

    def test_successful_robinhood_oauth_is_encrypted_and_not_an_email_account(self):
        self.http.request.side_effect=[{'client_id':'client','token_endpoint_auth_method':'none'},
            {'access_token':'private-access','refresh_token':'private-refresh','scope':'internal'}]
        url,binding=self.app.oauth_start('robinhood','ignored','https://host.tailnet.ts.net');q=parse_qs(urlsplit(url).query)
        self.app.oauth_finish('robinhood',{'state':q['state'],'code':['code']},binding,'https://host.tailnet.ts.net')
        self.assertTrue(self.app.rh_account());self.assertEqual(self.app.snapshot()['sections']['email'],[])
        self.assertNotIn(b'private-refresh',self.app.store.path.read_bytes())
        self.assertNotIn('private-access',json.dumps(self.app.snapshot()))

    def test_snapshot_import_is_real_timestamped_and_explicitly_not_unattended(self):
        payload={'watchlist':copy.deepcopy(WATCH),'retrieved_at':time.time(),'equities':{'results':[quote()]}}
        self.assertEqual(import_snapshot(self.app.store,payload),1)
        source=self.app.snapshot()['sections']['stocks'][0]
        self.assertEqual(source['state'],'snapshot');self.assertEqual(source['items'][0]['price'],102)
        self.assertIn('automatic refresh',source['error'])
        payload['retrieved_at']=0
        with self.assertRaises(ValueError):import_snapshot(self.app.store,payload)

    def test_account_catalog_encryption_and_selection_never_defaults(self):
        holdings.update_catalog(self.app.store,self.app.vault,[ACCOUNT])
        self.assertEqual(holdings.selected(self.app.store,self.app.vault),[])
        self.assertNotIn(b'123456789',self.app.store.path.read_bytes())
        status=holdings.public_status(self.app.store,self.app.vault)
        self.assertIn('6789',status['accounts'][0]['label'])
        self.assertNotIn('123456789',json.dumps(status))
        holdings.select_accounts(self.app.store,self.app.vault,{'accounts':[status['accounts'][0]['id']]})
        self.assertEqual(len(holdings.selected(self.app.store,self.app.vault)),1)
        with self.assertRaises(ValueError):holdings.select_accounts(self.app.store,self.app.vault,{'accounts':['forged']})

    def test_full_pagination_and_nonzero_position_filtering(self):
        client=Mock();client.call.side_effect=[{'positions':[{'symbol':'AAPL','quantity':'1'}],'next':'opaque'},
            {'positions':[{'symbol':'AAPL','quantity':'0'}]}, {'results':[quote()]}]
        rows=holdings.positions(client,[{'id':'id','account_number':'123456789','label':'••••6789','crypto':False,'options':False}],'America/New_York')
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['estimated_value'],102)
        self.assertEqual(client.call.call_args_list[1].args[1]['cursor'],'opaque')
        self.assertNotIn('123456789',json.dumps(rows))

    def test_failed_page_does_not_create_an_empty_or_partial_success(self):
        client=Mock();client.call.side_effect=[{'positions':[{'symbol':'AAPL','quantity':'1'}],'next':'opaque'},ProviderError()]
        with self.assertRaises(ProviderError):holdings.positions(client,[{'id':'id','account_number':'123456789','label':'a','crypto':False,'options':False}],'America/New_York')

    def test_options_underlying_quote_is_never_an_option_valuation(self):
        client=Mock();client.call.side_effect=[{'positions':[]},{'positions':[{'chain_symbol':'AAPL','option_id':'abc','quantity':'1','type':'long','expiration_date':'2026-12-18','average_price':'200','pending_assignment_quantity':'1'}]}, {'results':[quote()]}]
        rows=holdings.positions(client,[{'id':'id','account_number':'123456789','label':'a','crypto':False,'options':True}],'America/New_York')
        self.assertEqual(rows[0]['asset_type'],'option');self.assertNotIn('estimated_value',rows[0])
        self.assertIn('pending_assignment_quantity',rows[0]['pending'])

    def test_holdings_data_is_encrypted_and_disconnect_clears_it(self):
        self.app.store.account('a'*32,'robinhood','Robinhood',self.app.vault.seal({}))
        self.app.collect('robinhood:holdings',900,lambda:[{'symbol':'PRIVATE-TICKER','quantity':12}])
        self.assertNotIn(b'PRIVATE-TICKER',self.app.store.path.read_bytes())
        self.assertEqual(self.app.holdings_status()['positions']['items'][0]['quantity'],12)
        self.app.disconnect('a'*32)
        self.assertEqual(self.app.holdings_status()['positions']['items'],[])

    def test_late_holdings_poll_cannot_recreate_data_after_disconnect(self):
        self.app.store.account('a'*32,'robinhood','Robinhood',self.app.vault.seal({}))
        def fetch():
            self.app.disconnect('a'*32)
            return [{'symbol':'PRIVATE','quantity':10}]
        self.app.collect('robinhood:holdings',900,fetch)
        self.assertIsNone(self.app.store.cached('robinhood:holdings')['updated'])

    def test_notification_export_never_contains_email_text(self):
        from litai.manage import notification_status
        self.app.store.account('b'*32,'gmail','personal',self.app.vault.seal({}))
        self.app.store.save_mail_cache('email:'+'b'*32,self.app.vault.seal([{'subject':'private subject','sender':'private sender','summary':'private body','published':time.time(),'group':'needs attention'}]))
        result=notification_status(self.base/'data',self.config)
        raw=json.dumps(result)
        for secret in ('private subject','private sender','private body'):self.assertNotIn(secret,raw)
        self.assertEqual(result['email_counts_only'][0]['needs_attention'],1)

    def test_daily_briefing_has_sources_and_discloses_missing_coverage(self):
        client=Mock();client.call.return_value={'filings':[]}
        http=Mock();http.request.side_effect=ProviderError()
        result=holdings.daily(client,http,[{'symbol':'AAPL','account':'a','asset_type':'equity','quote':equity(quote())}],'America/New_York')
        self.assertEqual(len(result['issues']),1)
        self.assertIn('Factual briefing',result['summary_kind'])
        self.assertEqual(result['movers'][0]['price'],102)
