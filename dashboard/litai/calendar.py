"""Private Google calendar agenda. Fixed GET routes, encrypted cache, bounded pagination."""
from datetime import datetime, time as day_time, timedelta
import json
import time
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from .canvas import plain
from .net import ProviderError
from .providers import safe_link


def day_bounds(zone, now=None):
    zone = ZoneInfo(zone)
    today = datetime.fromtimestamp(time.time() if now is None else now, zone).date()
    start = datetime.combine(today, day_time.min, zone)
    end = datetime.combine(today + timedelta(days=1), day_time.min, zone)
    return start, end


def event_time(value, default_zone):
    if value.get('date'):
        return datetime.combine(datetime.strptime(value['date'], '%Y-%m-%d').date(), day_time.min, ZoneInfo(default_zone)).timestamp()
    date = datetime.fromisoformat(value['dateTime'].replace('Z','+00:00'))
    if date.tzinfo is None:
        date = date.replace(tzinfo=ZoneInfo(value.get('timeZone') or default_zone))
    return date.timestamp()


class Calendar:
    interval = 300
    def __init__(self, app): self.app = app

    def accounts(self):
        return [a for a in self.app.store.accounts() if a['provider'] == 'google_calendar']

    def pages(self, token, path, params):
        if path != '/users/me/calendarList' and not (path.startswith('/calendars/') and path.endswith('/events')):
            raise ValueError('Unapproved calendar route.')
        rows = []; seen = set(); page = None
        for _ in range(10):
            query = {**params, **({'pageToken':page} if page else {})}
            if not self.app.store.reserve('calendar',[(time.strftime('%Y-%m-%d',time.gmtime()),5000),
                    (time.strftime('%Y-%m-%dT%H:%M',time.gmtime()),100)]): raise ProviderError(429)
            result = self.app.http.request('https://www.googleapis.com/calendar/v3'+path+'?'+urlencode(query),
                hosts={'www.googleapis.com'}, bearer=token)
            items = result.get('items',[])
            if not isinstance(items,list) or len(items)>250: raise ProviderError()
            rows.extend(items); page = result.get('nextPageToken')
            if not page: return rows
            if not isinstance(page,str) or len(page)>4096 or page in seen: raise ProviderError()
            seen.add(page)
        raise ProviderError()  # Never silently publish a truncated calendar.

    def fetch(self, account):
        account, secret = self.app.provider_token(account['id'])
        token = secret['access_token']; zone = self.app.settings()['timezone']
        start,end = day_bounds(zone)
        raw = self.pages(token,'/users/me/calendarList',{'maxResults':250})
        calendars = [{'id':str(c['id']), 'name':plain(c.get('summary'),160), 'primary':bool(c.get('primary')),
                      'default':bool(c.get('primary') or c.get('selected'))}
                     for c in raw if c.get('id') and not c.get('deleted') and c.get('accessRole') != 'freeBusyReader']
        selected = self.app.store.get('calendar_selection:'+account['id'])
        ids = selected if selected is not None else [c['id'] for c in calendars if c['default']][:12]
        if len(ids)>12 or set(ids)-{c['id'] for c in calendars}: raise ValueError('Calendar selection is unavailable. Choose calendars again.')
        events = []; seen = set()
        for calendar in calendars:
            if calendar['id'] not in ids: continue
            rows = self.pages(token,'/calendars/'+quote(calendar['id'],safe='')+'/events',{
                'timeMin':start.isoformat(), 'timeMax':end.isoformat(), 'timeZone':zone,
                'singleEvents':'true', 'orderBy':'startTime', 'maxResults':250, 'showDeleted':'false'})
            for row in rows:
                if row.get('status') == 'cancelled' or row.get('attendees') and any(
                    a.get('self') and a.get('responseStatus') == 'declined' for a in row['attendees']): continue
                beginning = event_time(row.get('start',{}),zone); ending = event_time(row.get('end',{}),zone)
                if ending <= start.timestamp() or beginning >= end.timestamp(): continue
                # The same invitation on several connected calendars should appear once.
                identity = str(row.get('iCalUID') or calendar['id']+':'+str(row.get('id')))+':'+str(beginning)
                if identity in seen: continue
                seen.add(identity)
                events.append({'id':identity, 'title':plain(row.get('summary') or 'Busy',240),
                    'start':beginning,'end':ending,'all_day':bool(row.get('start',{}).get('date')),
                    'calendar':calendar['name'],'account':account['label'], 'source':'Google Calendar',
                    'location':plain(row.get('location'),240), 'url':safe_link(row.get('htmlLink',''))})
        return {'day':start.date().isoformat(),'timezone':zone,'events':events,'calendars':calendars,'selected':ids}

    def refresh(self):
        for account in self.accounts():
            key = 'calendar:'+account['id']
            if not self.app.due(key,self.interval): continue
            selection = self.app.store.get('calendar_selection:'+account['id'])
            try:
                result = self.fetch(account)
                with self.app.lock:
                    if any(a['id']==account['id'] for a in self.accounts()) and selection==self.app.store.get('calendar_selection:'+account['id']):
                        self.app.store.save_cache(key,self.app.vault.seal([result]))
            except Exception as error:
                with self.app.lock:
                    if any(a['id']==account['id'] for a in self.accounts()):
                        self.app.store.save_cache(key,state='reconnect' if isinstance(error,ProviderError) and error.code==401 else 'error',
                            error=str(error) if isinstance(error,ProviderError) else 'Calendar sync failed. Check API setup, consent, and calendar selection; cached data is retained.')

    def select(self, body):
        if not isinstance(body,dict) or set(body)!={'account_id','calendars'}: raise ValueError('Supply account ID and calendar IDs.')
        with self.app.lock:
            account = next((a for a in self.accounts() if a['id']==body['account_id']),None)
            if not account: raise ValueError('Connect the calendar account first.')
            cache = self.app.cache_view('calendar:'+account['id'],self.interval,encrypted=True)
            catalog = cache['items'][0].get('calendars',[]) if cache['items'] else []
            ids = body['calendars']
            if not isinstance(ids,list) or len(ids)>12 or any(not isinstance(x,str) for x in ids) or set(ids)-{c['id'] for c in catalog}:
                raise ValueError('Choose up to twelve calendars returned by this account.')
            self.app.store.put('calendar_selection:'+account['id'],list(dict.fromkeys(ids)))
            # Clear events from deselected calendars immediately, but retain the catalog.
            if cache['items']:
                result = cache['items'][0]; result.update(events=[],selected=ids)
                self.app.store.save_cache('calendar:'+account['id'],self.app.vault.seal([result]),state='pending')
                with self.app.store.db() as db: db.execute('UPDATE cache SET attempted=0 WHERE key=?',('calendar:'+account['id'],))
        self.app.event.set()
        return {'message':'Calendar selection saved. Agenda refresh is queued.'}

    def view(self):
        zone = self.app.settings()['timezone']; start,end = day_bounds(zone); today = start.date().isoformat()
        sources = []; events = []; seen = set()
        for account in self.accounts():
            view = self.app.cache_view('calendar:'+account['id'],self.interval,encrypted=True)
            data = view.pop('items'); result = data[0] if data else {}
            current = result.get('day')==today and result.get('timezone')==zone
            if result and not current:
                view.update(state='stale',error='A new day or timezone needs a fresh calendar sync. Previous events are hidden.')
            sources.append({**view,'account_id':account['id'],'name':account['label'],
                'calendars':result.get('calendars',[]),'selected':self.app.store.get('calendar_selection:'+account['id'],result.get('selected',[]))})
            if current:
                for event in result.get('events',[]):
                    if event['id'] not in seen:
                        events.append(event); seen.add(event['id'])
        classes = self.app.canvas.view(internal=True)
        due = [{k:x[k] for k in ('id','title','course','due','url')} for x in classes.get('assignments',[])
            if not x['submitted'] and x['due'] is not None and start.timestamp() <= x['due'] < end.timestamp()]
        return {'day':today,'timezone':zone,'sources':sources,'events':sorted(events,key=lambda x:(not x['all_day'],x['start'],x['title'])),
            'assignments':sorted(due,key=lambda x:x['due']), 'classes_state':classes['state'],'classes_updated':classes['updated'],
            'classes_error':classes['error'], 'refresh_seconds':self.interval,
            'summary_kind':'Factual daily agenda · not AI',
            'message':'Connect Google Calendar in Settings to include your events.' if not sources else 'Calendar events and unsubmitted Canvas assignments due today. Completed events remain visible for context.'}
