"""Fixed-endpoint school commutes; calendar text only informs bounded time estimates."""
from copy import deepcopy
from datetime import datetime, timedelta
import math
import re
import time
from zoneinfo import ZoneInfo

DEFAULT = {'enabled': False, 'home': [40.26991, -74.79989],
           'campus': [40.741697, -74.178851], 'morning': '07:00',
           'parking_minutes': 15, 'return_buffer_minutes': 15}
IDS = ('ewing-njit', 'njit-ewing')
COURSE = re.compile(r'\b(?:CS|CHEM|BIOL|BIOLOGY|MATH|PHYS|HIST|HUM|ENG|ENGL|IT|IS|ECE|ME|CE)\s*[- ]?\s*\d{3}[A-Z]?\b', re.I)


class Commute:
    def __init__(self, app): self.app = app

    def config(self):
        value = self.app.store.get('commute_profile')
        return self.app.vault.open(value) if value else deepcopy(DEFAULT)

    def save(self, body):
        if not isinstance(body, dict) or set(body) != set(DEFAULT):
            raise ValueError('Supply the documented commute settings only.')
        if type(body['enabled']) is not bool: raise ValueError('Choose whether school commutes are enabled.')
        for key in ('home', 'campus'):
            p = body[key]
            if (not isinstance(p, list) or len(p) != 2 or any(type(n) not in (int, float) or not math.isfinite(n) for n in p)
                    or not -90 <= p[0] <= 90 or not -180 <= p[1] <= 180):
                raise ValueError('Use latitude, longitude for each fixed endpoint.')
        if not isinstance(body['morning'], str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', body['morning']):
            raise ValueError('Use HH:MM for your usual morning departure.')
        for key in ('parking_minutes', 'return_buffer_minutes'):
            if type(body[key]) is not int or not 0 <= body[key] <= 90: raise ValueError('Buffers must be 0 to 90 minutes.')
        with self.app.lock:
            settings = deepcopy(self.app.settings())
            routes = [r for r in settings['routes'] if r['id'] not in IDS]
            if body['enabled']:
                for index, name in enumerate(('Ewing → NJIT', 'NJIT → Ewing')):
                    routes.append({'id': IDS[index], 'name': name, 'direction': 'To campus' if index == 0 else 'Home',
                        'origin': body['home'] if index == 0 else body['campus'],
                        'destination': body['campus'] if index == 0 else body['home'], 'roads': [],
                        'windows': [{'days': [0,1,2,3], 'start': '06:00' if index == 0 else '12:00',
                                     'end': '09:30' if index == 0 else '23:59'}], 'incident_bbox': None})
            if len(routes) > 8: raise ValueError('Keep at most six other routes before adding the two school commutes.')
            settings['routes'] = routes
            # One transaction prevents a worker observing mismatched profile/endpoints.
            sealed = self.app.vault.seal(body)
            import json
            with self.app.store.db() as db:
                for key, value in (('settings', settings), ('commute_profile', sealed)):
                    db.execute('INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)', (key, json.dumps(value)))
                for route_id in IDS:
                    db.execute('DELETE FROM cache WHERE key=?', ('route:'+route_id,))
        self.app.event.set()
        return {'message': 'Monday–Thursday school commutes saved. Calendar times guide estimates; traffic needs a TomTom key.'}

    def plan(self, agenda=None, now=None):
        config = self.config(); zone = self.app.settings()['timezone']
        now = now or datetime.now(ZoneInfo(zone)); stamp = now.timestamp()
        agenda = agenda if agenda is not None else self.app.calendar.view()
        sources = agenda.get('sources', [])
        fresh = (agenda.get('day') == now.date().isoformat() and bool(sources)
                 and all(s.get('state') == 'ready' and s.get('updated') and 0 <= stamp-s['updated'] <= 600 for s in sources))
        classes = []
        if fresh:
            for e in agenda.get('events', []):
                duration = e['end'] - e['start']
                if (not e['all_day'] and 900 <= duration <= 21600 and COURSE.search(e['title'])
                        and not re.search(r'\b(?:online|virtual|zoom|asynchronous|remote)\b', e['title']+' '+e.get('location',''), re.I)):
                    classes.append(e)
        classes.sort(key=lambda e: e['start'])
        morning = now.replace(hour=int(config['morning'][:2]), minute=int(config['morning'][3:]), second=0, microsecond=0)
        first = classes[0]['start'] if classes else None
        last = max((e['end'] for e in classes), default=None)
        outbound = {'id': IDS[0], 'name': 'Ewing → NJIT', 'planned_departure': morning.timestamp(),
                    'first_class': first, 'last_class': None, 'suggested_leave_by': None,
                    'basis': 'Usual morning departure; class arrival check needs fresh classes and a travel estimate.'}
        cached = self.app.cache_view('route:'+IDS[0], 300)
        if first and cached['state'] == 'ready' and cached['items']:
            seconds = cached['items'][0].get('seconds')
            if type(seconds) in (int, float) and seconds > 0:
                outbound['suggested_leave_by'] = first-config['parking_minutes']*60-seconds
                outbound['planned_departure'] = min(outbound['planned_departure'], outbound['suggested_leave_by'])
                outbound['basis'] = 'Usual departure, moved earlier if needed for the first class plus parking buffer; estimate only.'
        home = last+config['return_buffer_minutes']*60 if last else None
        inbound = {'id': IDS[1], 'name': 'NJIT → Ewing', 'planned_departure': home,
                   'first_class': None, 'last_class': last, 'suggested_leave_by': None,
                   'basis': 'Estimated after the last timed course event plus your buffer; you may leave at another time.' if home else
                            'Return time unknown. No fresh timed course events; check manually when ready to leave.'}
        for index, route in enumerate((outbound, inbound)):
            if index == 0:
                start = min(morning-timedelta(hours=1), datetime.fromtimestamp(outbound['planned_departure'], now.tzinfo)-timedelta(hours=1), now.replace(hour=6,minute=0,second=0,microsecond=0)).timestamp()
                end = morning.timestamp()+9000
            elif last:
                start = last-3600; end = min(last+10800, now.replace(hour=23,minute=59,second=59).timestamp())
            else:
                start = now.replace(hour=12,minute=0,second=0,microsecond=0).timestamp()
                end = now.replace(hour=23,minute=59,second=59).timestamp()
            manual = self.app.store.get('commute_manual:'+route['id'], 0) > stamp
            route['active_window'] = bool(config['enabled'] and (manual or now.weekday() in (0,1,2,3) and start <= stamp <= end))
            route['depart_at'] = 'now' if manual or not route['planned_departure'] or route['planned_departure'] <= stamp else datetime.fromtimestamp(route['planned_departure'], ZoneInfo(zone)).isoformat()
        return {'enabled': config['enabled'], 'config': config, 'days': [0,1,2,3], 'timezone': zone,
                'schedule_state': 'ready' if fresh and classes else 'unavailable',
                'message': 'Estimates use timed course events, not assignment deadlines. Review ambiguous or duplicate class entries in Calendar.',
                'endpoint_note': 'Defaults are approximate Ewing town center and NJIT main parking area (154 Summit Street). Choose closer fixed coordinates for accurate travel times.',
                'routes': [outbound, inbound]}

    def refresh_now(self, body):
        if not isinstance(body, dict) or set(body) != {'route_id'} or body['route_id'] not in IDS:
            raise ValueError('Choose one of the saved school commute routes.')
        if not self.config()['enabled']: raise ValueError('Save your school commute first.')
        with self.app.lock:
            self.app.store.put('commute_manual:'+body['route_id'], time.time()+900)
        self.app.event.set()
        return {'message': 'Traffic check queued for this direction. The five-minute cache and request budget still apply.'}
