"""A compact private in-app briefing assembled locally from existing caches."""
from datetime import datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo


def publication(value):
    try:
        if type(value) in (int, float): return value
        try: return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
        except ValueError: return parsedate_to_datetime(value).timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError): return 0


def build_briefing(snapshot):
    now = snapshot['now']; zone = ZoneInfo(snapshot['settings']['timezone'])
    day = datetime.fromtimestamp(now, zone).date().isoformat()
    def clock(t): return datetime.fromtimestamp(t, zone).strftime('%I:%M %p').lstrip('0')
    def source_state(sources):
        for state in ('error','reconnect','disconnected','stale','pending','empty'):
            if any(s.get('state') == state for s in sources): return state
        return 'ready' if sources else 'disconnected'
    cards = []
    def card(id, title, text, sources, items):
        cards.append({'id':id,'title':title,'text':text,'state':source_state(sources),
                      'updated':min((s['updated'] for s in sources if s.get('updated')),default=None),
                      'error':' · '.join(dict.fromkeys(s['error'] for s in sources if s.get('error'))) or None,'items':items})
    def row(title, detail='', url=''): return {'title':title,'detail':detail,'url':url}
    agenda = snapshot['agenda']; assignments = agenda['assignments']
    events = []
    for e in agenda['events']:
        if not (e['all_day'] or e['end'] > now or e['start'] == e['end'] and e['start'] >= now): continue
        if any(e['start']==a['due'] and e['title'].split(' [')[0].strip().casefold()==a['title'].strip().casefold() for a in assignments): continue
        events.append(row(e['title'], 'All day' if e['all_day'] else clock(e['start'])+'–'+clock(e['end']), e['url']))
    card('agenda','What’s coming up today', 'Upcoming and ongoing events. Check calendar freshness before relying on an empty day.', agenda['sources'], events)
    classes = snapshot['classes']
    work = [row(a['title'], a['course']+' · due '+clock(a['due']), a['url']) for a in assignments]
    work += [row('Deadline changed: '+a['title'],a['course']+' · '+(datetime.fromtimestamp(a['due'],zone).strftime('%b %d %I:%M %p') if a.get('due') else 'No due date'),a['url']) for a in classes.get('changes',[])[:3]]
    card('classes','Classes & deadlines', classes['briefing'], [classes], work)
    mail = snapshot['sections']['email']; count = sum(len(s['items']) for s in mail)
    attention = sum(x.get('group')=='needs attention' for s in mail for x in s['items'])
    card('email','Inbox',f'{count} recent messages across {len(mail)} accounts; {attention} may need attention. Grouping is a heuristic.',mail,[])
    stocks = snapshot['sections']['stocks']
    quotes = [q for s in stocks for q in s['items'] if type(q.get('price')) in (int,float) and q['price'] > 0]
    priority = {'SPY':0,'QQQ':1,'SMH':2}
    quotes.sort(key=lambda q:priority.get(q.get('symbol'),3))
    market = []
    for q in quotes[:3]:
        change = q.get('percent_change')
        detail = (format(change,'+.2f')+'% · ' if type(change) in (int,float) else 'Daily change unavailable · ')+q.get('market_status','Session unknown')
        if publication(q.get('published')): detail += ' · as of '+datetime.fromtimestamp(publication(q['published']),zone).strftime('%b %d %I:%M %p')
        market.append(row(q['symbol']+' · '+format(q['price'],',.4f').rstrip('0').rstrip('.'), detail))
    card('stocks','Market watch','Latest cached provider quotes; prices retain their source times and are not streaming.',stocks,market)
    daily = snapshot['holdings']['daily']; reports = daily['items']; report = reports[0] if reports else {}
    market_sources = [snapshot['holdings']['positions'], daily]
    if report and report.get('day') != day:
        market_sources = [*market_sources, {'state':'stale','error':'Daily holdings rundown is from a previous day.','updated':report.get('generated')}]
    moves = [row(m['symbol']+' · '+format(m['percent_change'],'+.2f')+'%', 'vs '+m['basis']+' · quote '+datetime.fromtimestamp(publication(m.get('published')),zone).strftime('%b %d %I:%M %p') if publication(m.get('published')) else 'Quote time unavailable') for m in report.get('movers',[])[:3]]
    news = sorted((n for n in report.get('news',[]) if now-7*86400 <= publication(n.get('published')) <= now),key=lambda n:publication(n.get('published')),reverse=True)
    moves += [row(n['title'],n['source']+' · '+str(n.get('published','')),n['url']) for n in news[:2]]
    moves += [row(f['symbol']+' · '+f['form']+' · '+f['date'],f['source'],f['url']) for f in report.get('filings',[])[:2]]
    text = report.get('headline','Daily holdings rundown is waiting for an authorized sync.')
    if report.get('issues'): text += f" {len(report['issues'])} provider coverage gaps; see Holdings."
    card('holdings','Holdings & company news',text,market_sources,moves)
    stories = [s for s in snapshot['sections']['news'] if s.get('section')!='video']
    latest = sorted((x for s in stories for x in s['items'] if now-3*86400 <= publication(x.get('published')) <= now),key=lambda x:publication(x.get('published')),reverse=True)
    card('news','News', 'Publisher reports with original links. Local coverage needs a selected local feed.' if not any(s.get('section')=='local' for s in stories) else 'Latest available publisher reports.',stories,[row(n['title'],n['source']+' · '+str(n.get('published','')),n['url']) for n in latest[:3]])
    traffic = snapshot['sections']['traffic']; plans = {p['id']:p for p in snapshot['commute']['routes']}
    road = []
    for s in traffic:
        plan = plans.get(s['key'].removeprefix('route:')) if snapshot['commute']['enabled'] else None
        detail = plan['basis'] if plan else 'Saved route'
        if plan and plan['planned_departure']: detail += ' · planned '+clock(plan['planned_departure'])
        if s['items']:
            t = s['items'][0]; detail += f" · {int((t['seconds']+59)//60)} min"
            detail += ' · forecast' if t.get('forecast') else ' · leaving now'
        road.append(row(s['name'],detail))
    card('traffic','Your commute', 'Monday–Thursday · usual departure 7 a.m. · return estimated from classes.' if snapshot['commute']['enabled'] else 'Set up Ewing ↔ NJIT in Traffic to follow both directions.',traffic,road)
    return {'day':day,'timezone':str(zone),'updated':now,'summary_kind':'Factual summary assembled on Mount Olympus · not AI',
            'message':'Your daily briefing lives here. Sections update independently; source times and errors are shown below.', 'sections':cards}
