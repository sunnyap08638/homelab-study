"""School commute inference, cached traffic and private briefing boundaries."""
import copy
from datetime import datetime
import json
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
from zoneinfo import ZoneInfo
import test_litai as fixtures
from litai.commute import DEFAULT
from litai.providers import TomTom


class CommuteTests(unittest.TestCase):
    setUp = fixtures.LitaiTests.setUp

    def enable(self):
        profile = {**copy.deepcopy(DEFAULT), 'enabled': True}
        self.app.commute.save(profile)
        return profile

    def agenda(self, now):
        def event(title,hour,duration=80,location='Campus'):
            start=now.replace(hour=hour,minute=0).timestamp()
            return {'id':title,'title':title,'start':start,'end':start+duration*60,'location':location,'all_day':False,'url':'https://calendar.google.com'}
        return {'day':now.date().isoformat(),'sources':[{'state':'ready','updated':now.timestamp()}],
                'events':[event('Biology 200',8),event('CS 341',13),event('CHEM 125A',18,170),
                          event('Homework CS 288',23,0),event('CS 101 online',22)]}

    def test_timed_classes_drive_return_not_deadlines_or_online_events(self):
        self.enable();now=datetime(2026,11,19,6,tzinfo=ZoneInfo('America/New_York'))
        plan=self.app.commute.plan(self.agenda(now),now)
        self.assertEqual(plan['schedule_state'],'ready')
        self.assertEqual(datetime.fromtimestamp(plan['routes'][1]['planned_departure'],now.tzinfo).strftime('%H:%M'),'21:05')
        self.assertTrue(plan['routes'][0]['active_window']);self.assertFalse(plan['routes'][1]['active_window'])
        self.assertIn('07:00:00-05:00',plan['routes'][0]['depart_at'])

    def test_stale_calendar_fails_to_fallback_without_inventing_return(self):
        self.enable();now=datetime(2026,11,19,14,tzinfo=ZoneInfo('America/New_York'))
        agenda=self.agenda(now);agenda['sources'][0]['state']='stale'
        plan=self.app.commute.plan(agenda,now)
        self.assertIsNone(plan['routes'][1]['planned_departure'])
        self.assertEqual(plan['schedule_state'],'unavailable');self.assertTrue(plan['routes'][1]['active_window'])
        agenda['sources'][0].update(state='ready',updated=now.timestamp()-601)
        self.assertIsNone(self.app.commute.plan(agenda,now)['routes'][1]['last_class'])

    def test_weekends_and_dst_use_local_times_and_manual_still_obeys_cache(self):
        self.enable()
        for now in (datetime(2026,11,20,7,tzinfo=ZoneInfo('America/New_York')),
                    datetime(2026,11,21,7,tzinfo=ZoneInfo('America/New_York'))):
            self.assertFalse(any(x['active_window'] for x in self.app.commute.plan(self.agenda(now),now)['routes']))
        summer=datetime(2027,3,15,6,tzinfo=ZoneInfo('America/New_York'))
        self.assertIn('07:00:00-04:00',self.app.commute.plan(self.agenda(summer),summer)['routes'][0]['depart_at'])
        self.app.store.put('commute_manual:njit-ewing',summer.timestamp()+100)
        self.assertTrue(self.app.commute.plan(self.agenda(summer),summer)['routes'][1]['active_window'])

    def test_parking_buffer_can_suggest_earlier_morning(self):
        self.enable();now=datetime(2026,11,19,6,tzinfo=ZoneInfo('America/New_York'))
        self.app.store.save_cache('route:ewing-njit',[{'seconds':7200}])
        plan=self.app.commute.plan(self.agenda(now),now)
        self.assertEqual(datetime.fromtimestamp(plan['routes'][0]['planned_departure'],now.tzinfo).strftime('%H:%M'),'05:45')

    def test_profile_does_not_overwrite_other_routes_and_rejects_injected_data(self):
        settings=self.app.settings();settings['routes']=[fixtures.LitaiTests.route()];self.app.save_settings(settings)
        profile=self.enable();self.assertEqual(len(self.app.settings()['routes']),3)
        self.assertEqual(self.app.settings()['routes'][0],fixtures.LitaiTests.route())
        self.assertNotIn('40.26991',self.app.store.get('commute_profile'))
        for extra in ({**profile,'command':'curl evil'},{**profile,'home':[float('nan'),0]},
                      {**profile,'parking_minutes':True},{**profile,'morning':'25:00'}):
            with self.assertRaises(ValueError):self.app.commute.save(extra)
        self.app.commute.save({**profile,'enabled':False})
        self.assertEqual(self.app.settings()['routes'],[fixtures.LitaiTests.route()])

    def test_missing_key_and_repeated_manual_refresh_never_bypass_cache(self):
        self.enable();self.app.refresh_section('traffic');self.http.request.assert_not_called()
        for _ in range(2):self.app.commute.refresh_now({'route_id':'ewing-njit'})
        self.app.config['tomtom_key']='test-tomtom-key'
        self.http.request.return_value={'routes':[{'summary':{'travelTimeInSeconds':3600,'lengthInMeters':80000}}]}
        self.app.refresh_section('traffic');first_count=self.http.request.call_count
        self.app.refresh_section('traffic')
        self.assertGreaterEqual(first_count,1);self.assertLessEqual(first_count,2)
        self.assertEqual(self.http.request.call_count,first_count)
        period=datetime.now(ZoneInfo('UTC')).strftime('%Y-%m')
        with self.app.store.db() as db:
            db.execute('INSERT OR REPLACE INTO budgets(provider,period,used) VALUES(?,?,?)',('routing',period,18000))
            db.execute("UPDATE cache SET attempted=0 WHERE key LIKE 'route:%'")
        self.app.refresh_section('traffic')
        self.assertEqual(self.http.request.call_count,first_count)
        self.assertEqual(self.app.store.cached('route:ewing-njit')['state'],'deferred')
        with self.assertRaises(ValueError):self.app.commute.refresh_now({'route_id':'some-other-route'})

    def test_tomtom_forecast_and_actual_route_alerts_not_area_inference(self):
        self.http.request.return_value={'routes':[{'summary':{'travelTimeInSeconds':4200,'lengthInMeters':80000,'trafficDelayInSeconds':300},
            'sections':[{'sectionType':'TRAFFIC','simpleCategory':'ROAD_WORK','delayInSeconds':180}]}]}
        row=TomTom(self.http,'private-key').route(fixtures.LitaiTests.route(),depart_at='2026-11-19T07:00:00-05:00')
        query=parse_qs(urlsplit(self.http.request.call_args.args[0]).query)
        self.assertEqual(query['departAt'],['2026-11-19T07:00:00-05:00'])
        self.assertTrue(row['forecast']);self.assertEqual(row['route_alerts'][0]['description'],'Road Work')
        self.assertNotIn('private-key',json.dumps(row))

    def test_inflight_old_route_cannot_repopulate_after_edit(self):
        self.enable()
        def edit_while_fetching():
            self.app.commute.save({**self.app.commute.config(),'home':[40.28,-74.8]})
            return [{'seconds':999}]
        self.app.collect('route:ewing-njit',300,edit_while_fetching)
        self.assertIsNone(self.app.store.cached('route:ewing-njit')['updated'])

    def test_key_storage_requires_confirmation_is_private_and_never_returns_secret(self):
        for body in ({'key':'tomtom-secret','confirm_free_plan':False},{'key':'http://evil','confirm_free_plan':True}):
            with self.assertRaises(ValueError):self.app.save_tomtom_key(body)
        result=self.app.save_tomtom_key({'key':'tomtom-secret','confirm_free_plan':True})
        path=self.config/'providers.json'
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertTrue(self.app.snapshot()['connections']['traffic'])
        self.assertNotIn('tomtom-secret',json.dumps(result)+json.dumps(self.app.snapshot()))
        path.write_text('{}')
        with self.assertRaises(ValueError):self.app.save_tomtom_key({'key':'another-secret','confirm_free_plan':True})

    def test_in_app_briefing_has_states_and_keeps_email_text_out_of_summary(self):
        self.app.store.account('a'*32,'gmail','Personal',self.app.vault.seal({'permission_mode':'readonly'}))
        self.app.store.save_mail_cache('email:'+'a'*32,self.app.vault.seal([{'id':'one','subject':'Private subject','summary':'Private preview','published':time.time(),'group':'needs attention'}]))
        snapshot=self.app.snapshot();brief=snapshot['briefing']
        self.assertIn('Your daily briefing lives here',brief['message'])
        self.assertNotIn('Private subject',json.dumps(brief));self.assertNotIn('Private preview',json.dumps(brief))
        cards={c['id']:c for c in brief['sections']}
        self.assertIn('1 recent messages',cards['email']['text'])
        self.assertEqual(cards['traffic']['state'],'disconnected')

    def test_briefing_deduplicates_calendar_deadlines_and_reports_old_daily_data(self):
        from litai.briefing import build_briefing
        s=self.app.snapshot();now=s['now']
        s['agenda']['assignments']=[{'id':'x','title':'Reading','course':'BIOL200','due':now+100,'url':'https://njit.instructure.com/courses/1/assignments/2'}]
        s['agenda']['events']=[{'id':'x','title':'Reading [BIOL200]','start':now+100,'end':now+100,'all_day':False,'url':'https://calendar.google.com'},
                               {'id':'ended','title':'Ended','start':now-200,'end':now-100,'all_day':False,'url':'https://calendar.google.com'}]
        s['holdings']['positions']['state']='ready';s['holdings']['daily']['state']='ready'
        s['holdings']['daily']['items']=[{'day':'2000-01-01','generated':1,'headline':'Old report','movers':[],
            'news':[{'title':'Ancient headline','published':1,'source':'Publisher','url':'https://example.com'}],'filings':[],'issues':[]}]
        b={c['id']:c for c in build_briefing(s)['sections']}
        self.assertEqual(b['agenda']['items'],[]);self.assertEqual(len(b['classes']['items']),1)
        self.assertEqual(b['holdings']['state'],'stale');self.assertNotIn('Ancient headline',json.dumps(b))
