"""Bounded provider adapters. The only optional mail write removes the unread flag."""
import base64
import hashlib
from html.parser import HTMLParser
import json
import math
import re
import time
from urllib.parse import urlencode, urlsplit, quote
from xml.etree import ElementTree as ET

from .net import ProviderError

GMAIL_SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
MICROSOFT_SCOPE = 'offline_access https://graph.microsoft.com/Mail.Read'
GMAIL_MODIFY = 'https://www.googleapis.com/auth/gmail.modify'
CALENDAR_SCOPE = 'openid email https://www.googleapis.com/auth/calendar.events.readonly https://www.googleapis.com/auth/calendar.calendarlist.readonly'
OAUTH = {
    'gmail': {'authorize': 'https://accounts.google.com/o/oauth2/v2/auth',
              'token': 'https://oauth2.googleapis.com/token', 'scope': GMAIL_SCOPE},
    'microsoft': {'authorize': 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize',
                  'token': 'https://login.microsoftonline.com/common/oauth2/v2.0/token', 'scope': MICROSOFT_SCOPE},
}
OAUTH['google_calendar'] = {**OAUTH['gmail'], 'scope': CALENDAR_SCOPE}


def oauth_scope(provider, mode='readonly'):
    if mode not in ('readonly', 'mark_read') or mode == 'mark_read' and provider not in ('gmail','microsoft'):
        raise ValueError('Invalid email permission mode.')
    return (GMAIL_MODIFY if provider == 'gmail' else 'offline_access https://graph.microsoft.com/Mail.ReadWrite') if mode == 'mark_read' else OAUTH[provider]['scope']
# Owner selects publishers; feed text never supplies URLs for server-side fetching.
FEED_HOSTS = {'feeds.bbci.co.uk', 'feeds.npr.org', 'www.theguardian.com', 'rss.nytimes.com',
              'www.njspotlightnews.org', 'www.nj.com', 'www.youtube.com', 'feeds.finance.yahoo.com'}
DEFAULT_FEEDS = [
    {'name': 'BBC World', 'url': 'https://feeds.bbci.co.uk/news/world/rss.xml', 'section': 'world'},
    {'name': 'NPR World', 'url': 'https://feeds.npr.org/1004/rss.xml', 'section': 'world'},
]


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []
    def handle_data(self, data):
        self.parts.append(data)


def text(value, limit=500):
    p = PlainText(); p.feed(str(value or ''))
    return re.sub(r'\s+', ' ', ' '.join(p.parts)).strip()[:limit]


def safe_link(url):
    try:
        p = urlsplit(url)
        return url if p.scheme == 'https' and p.hostname and not p.username and not p.password else ''
    except ValueError:
        return ''


def group(subject, snippet, unread=False, newsletter=False):
    if newsletter:
        return 'newsletters'
    return 'needs attention' if unread else 'updates'


class CursorExpired(Exception):
    pass


class EmailAdapter:
    """Polling returns a bounded authoritative inbox window, never merges a partial delta.

    Future incremental adapters override incremental() and return the same item shape.
    An expired cursor always falls back to a fresh snapshot; never skip messages silently.
    """
    def __init__(self, transport, provider):
        self.http, self.provider = transport, provider

    def incremental(self, token, cursor):
        raise CursorExpired()  # Deliberately use polling in v1.

    def sync(self, token, cursor=None):
        if cursor:
            try:
                return self.incremental(token, cursor)
            except CursorExpired:
                pass
            except ProviderError as error:
                if error.code not in (404, 410):
                    raise
        return self.poll(token)

    def poll(self, token):
        if self.provider == 'gmail':
            base = 'https://gmail.googleapis.com/gmail/v1/users/me'
            data = self.http.request(base + '/messages?' + urlencode({'labelIds': 'INBOX', 'maxResults': 50}),
                                     hosts={'gmail.googleapis.com'}, bearer=token)
            items = []
            for row in data.get('messages', [])[:50]:
                message_id = row['id']
                if not re.fullmatch(r'[a-zA-Z0-9_-]+', message_id):
                    continue
                m = self.http.request(base + '/messages/' + message_id + '?format=metadata',
                                      hosts={'gmail.googleapis.com'}, bearer=token)
                h = {x['name'].lower(): x['value'] for x in m.get('payload', {}).get('headers', [])}
                title, snippet = text(h.get('subject'), 250), text(m.get('snippet'))
                labels = m.get('labelIds', [])
                items.append({'id': m['id'], 'sender': text(h.get('from'), 250), 'subject': title,
                              'published': int(m.get('internalDate', 0))/1000, 'summary': snippet,
                              'is_read': 'UNREAD' not in labels,
                              'summary_kind': 'provider preview', 'group': group(title, snippet, 'UNREAD' in labels,
                                  bool(h.get('list-unsubscribe')) or 'CATEGORY_PROMOTIONS' in labels),
                              'url': 'https://mail.google.com/mail/u/?authuser={account}#inbox/' + message_id})
            return {'items': items, 'cursor': None, 'full_snapshot': True}
        base = 'https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages?'
        data = self.http.request(base + urlencode({'$top': 50, '$orderby': 'receivedDateTime desc',
                            '$select': 'id,subject,from,receivedDateTime,bodyPreview,isRead,webLink'}),
                                 hosts={'graph.microsoft.com'}, bearer=token)
        items = []
        for m in data.get('value', [])[:50]:
            sender = m.get('from', {}).get('emailAddress', {})
            title, snippet = text(m.get('subject'), 250), text(m.get('bodyPreview'))
            items.append({'id': m['id'], 'sender': text(sender.get('name') or sender.get('address'), 250),
                          'subject': title, 'published': m.get('receivedDateTime'), 'summary': snippet,
                          'is_read': bool(m.get('isRead')),
                          'summary_kind': 'provider preview', 'group': group(title, snippet, not m.get('isRead'),
                                  'unsubscribe' in snippet.lower()), 'url': safe_link(m.get('webLink', ''))})
        return {'items': items, 'cursor': None, 'full_snapshot': True}

    def body(self, token, message_id):
        """Fetch only this cached message; no attachments, remote images or HTML execution."""
        identity = quote(message_id, safe='')
        if self.provider == 'gmail':
            result = self.http.request('https://gmail.googleapis.com/gmail/v1/users/me/messages/'+identity+'?format=full',
                hosts={'gmail.googleapis.com'}, bearer=token)
            pieces = []; visited = 0
            def visit(part, depth=0):
                nonlocal visited
                visited += 1
                if depth > 12 or visited > 100: raise ProviderError()
                if part.get('filename'): return
                kind = part.get('mimeType', '')
                if kind in ('text/plain','text/html'):
                    encoded = part.get('body',{}).get('data','')
                    try:
                        value = base64.urlsafe_b64decode(encoded+'='*(-len(encoded)%4)).decode('utf-8',errors='replace')[:100000]
                    except (ValueError, TypeError): raise ProviderError() from None
                    from .canvas import plain
                    pieces.append((kind, value if kind == 'text/plain' else plain(value,100000)))
                for child in part.get('parts',[]): visit(child,depth+1)
            visit(result.get('payload',{}))
            preferred = [v for k,v in pieces if k == 'text/plain'] or [v for _,v in pieces]
            return '\n\n'.join(preferred)[:100000] or 'No inline message text. Open the original for attachments.'
        result = self.http.request('https://graph.microsoft.com/v1.0/me/messages/'+identity+'?'+urlencode({'$select':'body'}),
            hosts={'graph.microsoft.com'}, bearer=token)
        from .canvas import plain
        body = result.get('body',{})
        return (body.get('content','')[:100000] if body.get('contentType','').lower() == 'text' else plain(body.get('content'),100000)) or 'No inline message text.'

    def mark_read(self, token, message_id):
        identity = quote(message_id, safe='')
        if self.provider == 'gmail':
            self.http.request('https://gmail.googleapis.com/gmail/v1/users/me/messages/'+identity+'/modify',
                hosts={'gmail.googleapis.com'}, bearer=token, payload={'removeLabelIds':['UNREAD']})
        elif self.provider == 'microsoft':
            self.http.request('https://graph.microsoft.com/v1.0/me/messages/'+identity,
                hosts={'graph.microsoft.com'}, bearer=token, payload={'isRead':True}, method='PATCH')
        else: raise ValueError('Unsupported mail provider.')


class TwelveData:
    source = 'Twelve Data'
    def __init__(self, http, key):
        self.http, self.key = http, key
    def quote(self, symbol):
        q = self.http.request('https://api.twelvedata.com/quote?' + urlencode({'symbol': symbol, 'apikey': self.key}),
                              hosts={'api.twelvedata.com'})
        if q.get('status') == 'error':
            raise ProviderError(int(q.get('code', 503)))
        if any(not math.isfinite(float(q[k])) for k in ('close','change','percent_change')):
            raise ProviderError()
        return {'id': symbol, 'symbol': symbol, 'price': float(q['close']), 'change': float(q['change']),
                'percent_change': float(q['percent_change']), 'currency': q.get('currency', ''),
                'market_status': 'open' if q.get('is_market_open') is True else 'closed' if q.get('is_market_open') is False else 'unknown',
                'source': self.source, 'published': q.get('datetime'), 'provider_timestamp': q.get('timestamp'),
                'delay': 'Cached snapshot; delay/market entitlement unverified', 'retrieved': time.time()}


class News:
    def __init__(self, http):
        self.http = http
    def feed(self, source):
        host = urlsplit(source['url']).hostname
        if host not in FEED_HOSTS:
            raise ValueError('Select an approved publisher host.')
        raw = self.http.request(source['url'], hosts={host}, raw=True)
        if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
            raise ValueError('Unsafe feed XML rejected.')
        root = ET.fromstring(raw)
        items = []
        atom = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
        entries = root.findall('.//item') or root.findall('a:entry', atom)
        for item in entries[:30]:
            def value(name, fallback=''):
                return item.findtext(name, fallback, atom)
            link = value('link') or next((x.get('href') for x in item.findall('a:link', atom)
                                         if x.get('rel', 'alternate') == 'alternate'), '')
            title = text(value('title') or value('a:title'), 250)
            video_id = value('yt:videoId')
            if source['section'] == 'video' and not re.fullmatch('[A-Za-z0-9_-]{11}', video_id):
                continue
            if not title or not safe_link(link):
                continue
            normalized = re.sub(r'[^\w]+', '', title.casefold())
            items.append({'id': hashlib.sha256(normalized.encode()).hexdigest()[:24], 'title': title,
                          'summary': text(value('description') or value('a:summary'), 350),
                          'summary_kind': 'publisher excerpt', 'url': safe_link(link), 'source': source['name'],
                          'published': value('pubDate') or value('a:published'), 'section': source['section'],
                          'video_id': video_id or None, 'duration': None})
        return items

    def short_videos(self, items, key):
        """Only verified <=5 min, embeddable videos become inline video cards."""
        if not key or not items:
            return []
        ids = ','.join(x['video_id'] for x in items[:30])
        data = self.http.request('https://www.googleapis.com/youtube/v3/videos?' + urlencode({
            'part': 'contentDetails,status', 'id': ids, 'key': key}), hosts={'www.googleapis.com'})
        details = {x['id']: x for x in data.get('items', [])}
        result = []
        for item in items:
            d = details.get(item['video_id'], {})
            m = re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', d.get('contentDetails', {}).get('duration', ''))
            if not m:
                continue
            seconds = sum(int(n or 0)*s for n,s in zip(m.groups(), (3600,60,1)))
            if 0 < seconds <= 300 and d.get('status', {}).get('embeddable') is True:
                result.append({**item, 'duration': seconds})
        return result


class TomTom:
    def __init__(self, http, key):
        self.http, self.key = http, key
    def route(self, route, *, depart_at='now'):
        points = ':'.join(','.join(str(n) for n in route[p]) for p in ('origin', 'destination'))
        data = self.http.request('https://api.tomtom.com/routing/1/calculateRoute/' + points + '/json?' +
                                 urlencode({'key': self.key, 'traffic': 'true', 'departAt': depart_at,
                                            'computeTravelTimeFor': 'all', 'routeRepresentation': 'summaryOnly', 'sectionType':'traffic'}),
                                 hosts={'api.tomtom.com'})
        s = data['routes'][0]['summary']
        alerts = [{'description':text(x.get('simpleCategory','OTHER').replace('_',' ').title()),
                   'delay_seconds':x.get('delayInSeconds')} for x in data['routes'][0].get('sections',[])[:100]
                  if x.get('sectionType')=='TRAFFIC'][:20]
        return {'id': route['id'], 'name': route['name'], 'direction': route['direction'], 'roads': route['roads'],
                'seconds': s['travelTimeInSeconds'], 'delay_seconds': s.get('trafficDelayInSeconds'),
                'distance_meters': s['lengthInMeters'], 'source': 'TomTom', 'retrieved': time.time(),
                'departure':depart_at, 'forecast':depart_at!='now', 'route_alerts':alerts}
    def incidents(self, route):
        # Explicit user box; avoids claiming an endpoint rectangle is a route corridor.
        if not route.get('incident_bbox'):
            return None
        data = self.http.request('https://api.tomtom.com/traffic/services/5/incidentDetails?' + urlencode({
            'key': self.key, 'bbox': ','.join(str(n) for n in route['incident_bbox']), 'language': 'en-US',
            'fields': '{incidents{type,properties{iconCategory,events{description},from,to,roadNumbers}}}',
            'timeValidityFilter': 'present'}), hosts={'api.tomtom.com'})
        roads = {r.casefold().replace(' ', '') for r in route['roads']}
        result = []
        for x in data.get('incidents', [])[:100]:
            p = x.get('properties', {})
            if roads and not roads.intersection(str(r).casefold().replace(' ', '') for r in p.get('roadNumbers', [])):
                continue
            result.append({'description': text('; '.join(e.get('description', '') for e in p.get('events', []))),
                           'from': text(p.get('from')), 'to': text(p.get('to'))})
        return result[:20]
