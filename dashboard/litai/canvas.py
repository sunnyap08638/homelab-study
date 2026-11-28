"""Read-only Canvas assignments. No submissions, grades, file downloads or model calls."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .net import ProviderError


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.hidden=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'): self.hidden+=1
    def handle_endtag(self, tag):
        if tag in ('script','style'): self.hidden=max(0,self.hidden-1)
    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)


def plain(value, limit=700):
    parser=TextOnly(); parser.feed(str(value or '')[:100000])
    return re.sub(r'\s+', ' ', ' '.join(parser.parts)).strip()[:limit]


def origin_checked(value):
    if not isinstance(value,str): raise ValueError('Enter your Canvas HTTPS address.')
    p=urlsplit(value.strip())
    if (p.scheme!='https' or not p.hostname or not re.fullmatch(r'[a-z0-9-]+\.instructure\.com',p.hostname)
            or p.username or p.password or p.port not in (None,443) or p.query or p.fragment
            or p.path.rstrip('/') not in ('','/courses')):
        raise ValueError('Use your school Canvas address, such as https://njit.instructure.com.')
    return 'https://'+p.hostname


def due_time(value):
    try:
        date=datetime.fromisoformat(value.replace('Z','+00:00'))
        return date.timestamp() if date.tzinfo else None
    except (AttributeError,ValueError,TypeError): return None


class Canvas:
    def __init__(self, app):
        self.app=app; self.lock=threading.Lock()

    def connect(self, body):
        if not isinstance(body,dict) or set(body)!={'url','token'}: raise ValueError('Supply only Canvas URL and access token.')
        origin=origin_checked(body['url']); token=body['token']
        if not isinstance(token,str) or not 10<=len(token)<=4096 or any(c.isspace() for c in token):
            raise ValueError('Enter a Canvas access token in this secure form.')
        encrypted=self.app.vault.seal({'origin':origin,'token':token,'generation':secrets.token_hex(16)})
        # Test only a fixed GET route before replacing a working connection.
        self.pages(origin,token,'/api/v1/courses?enrollment_state=active&per_page=100')
        with self.lock:
            self.app.store.put('canvas_connection',encrypted)
            with self.app.store.db() as db: db.execute("DELETE FROM cache WHERE key='canvas:assignments'")
        self.app.event.set()
        return {'message':'Canvas connected. Assignments will sync within 30 seconds.'}

    def disconnect(self):
        with self.lock:
            self.app.store.put('canvas_connection',None)
            with self.app.store.db() as db: db.execute("DELETE FROM cache WHERE key='canvas:assignments'")
        return {'message':'Canvas connection and cached coursework removed. Revoke the token in Canvas Settings.'}

    def pages(self, origin, token, path):
        allowed=urlsplit(path).path
        if not re.fullmatch(r'(?:/api/v1/courses(?:/[0-9]+/assignments)?|/api/v1/users/self/favorites/courses)',allowed): raise ValueError('Unapproved Canvas route.')
        url=origin+path; seen=set(); items=[]
        for _ in range(10):
            p=urlsplit(url)
            if (p.scheme!='https' or p.netloc!=urlsplit(origin).netloc or p.path!=allowed
                    or p.username or p.password or p.fragment or url in seen): raise ProviderError()
            seen.add(url)
            now=time.gmtime()
            if not self.app.store.reserve('canvas',[(time.strftime('%Y-%m-%d',now),3000),(time.strftime('%Y-%m-%dT%H:%M',now),50)]):
                raise ProviderError(429)
            result,headers=self.app.http.request(url,hosts={p.hostname},bearer=token,with_headers=True)
            if not isinstance(result,list) or len(result)>100: raise ProviderError()
            items.extend(result)
            matches=re.findall(r'<([^<>]+)>\s*;\s*rel="next"',headers.get('link',''))
            if not matches: return items
            if len(matches)!=1: raise ProviderError()
            url=matches[0]
        raise ProviderError()  # Never present truncated pagination as a complete sync.

    def fetch(self, connection):
        origin=connection['origin']; token=connection['token']
        raw_courses=self.pages(origin,token,'/api/v1/courses?enrollment_state=active&per_page=100')
        coverage='Following courses returned by Canvas active enrollments.'
        if len(raw_courses)>20:
            favorites=self.pages(origin,token,'/api/v1/users/self/favorites/courses?per_page=100')
            ids={str(x.get('id')) for x in favorites}
            available=len(raw_courses)
            raw_courses=[x for x in raw_courses if str(x.get('id')) in ids]
            if not raw_courses or len(raw_courses)>20:
                raise ValueError('Canvas returned many current and historical enrollments. Star one to twenty current courses on your Canvas dashboard, then refresh Mount Olympus.')
            coverage=f'Following {len(raw_courses)} Canvas dashboard favorites from {available} enrollments. Star or unstar courses in Canvas to change coverage.'
        courses=[]; assignments=[]; seen=set()
        for course in raw_courses:
            cid=str(course.get('id',''))
            if not cid.isdigit() or course.get('access_restricted_by_date'): raise ProviderError(403)
            if course.get('workflow_state')=='unpublished': continue
            name=plain(course.get('name') or course.get('course_code'),160)
            courses.append({'id':cid,'name':name,'url':origin+'/courses/'+cid})
            rows=self.pages(origin,token,'/api/v1/courses/'+cid+'/assignments?include[]=submission&per_page=100')
            for row in rows:
                aid=str(row.get('id','')); identity=cid+':'+aid
                if not aid.isdigit() or identity in seen or row.get('published') is False: continue
                seen.add(identity); submission=row.get('submission') or {}
                if len(assignments)>=2000: raise ProviderError()
                assignments.append({'id':identity,'course':name,'course_id':cid,'title':plain(row.get('name'),240),
                    'due':due_time(row.get('due_at')),'submitted':submission.get('workflow_state') in ('submitted','graded','pending_review') or bool(submission.get('submitted_at')) or bool(submission.get('excused')),
                    'summary':plain(row.get('description')),'summary_kind':'Canvas instructions excerpt · not AI',
                    'url':origin+'/courses/'+cid+'/assignments/'+aid})
        return {'courses':courses,'assignments':assignments,'coverage':coverage,'day':datetime.now(ZoneInfo(self.app.settings()['timezone'])).date().isoformat()}

    def refresh(self):
        encrypted=self.app.store.get('canvas_connection')
        if not encrypted or not self.app.due('canvas:assignments',900): return
        try:
            result=self.fetch(self.app.vault.open(encrypted))
            with self.lock:
                if self.app.store.get('canvas_connection')!=encrypted: return
                old=self.view(internal=True); old_by_id={x['id']:x for x in old.get('assignments',[])}
                changes=[{'id':x['id'],'title':x['title'],'course':x['course'],'due':x['due'],'url':x['url']} for x in result['assignments']
                         if x['id'] not in old_by_id or any(x[k]!=old_by_id[x['id']].get(k) for k in ('due','submitted','title'))]
                # The first sync establishes a baseline, not a fabricated list of changes.
                today=datetime.now(ZoneInfo(self.app.settings()['timezone'])).date().isoformat()
                prior=old.get('changes',[]) if old.get('day')==today else []
                result['changes']=list({x['id']:x for x in prior+(changes if old_by_id else [])}.values())[-100:]
                self.app.store.save_cache('canvas:assignments',self.app.vault.seal([result]))
        except Exception as error:
            with self.lock:
                if self.app.store.get('canvas_connection')==encrypted:
                    message=str(error) if isinstance(error,(ProviderError,ValueError)) and (isinstance(error,ProviderError) or str(error).startswith('Canvas returned many')) else 'Canvas sync failed. Check connection and course access; last successful data is retained.'
                    self.app.store.save_cache('canvas:assignments',state='error',error=message)

    def view(self, internal=False):
        connected=bool(self.app.store.get('canvas_connection'))
        view=self.app.cache_view('canvas:assignments',900,encrypted=True,
            reason=None if connected else 'Connect NJIT Canvas in Mount Olympus → Classes. No coursework has been imported.')
        result=view['items'][0] if view['items'] else {'courses':[],'assignments':[],'changes':[]}
        assignments=result.get('assignments',[]); now=time.time()
        upcoming=sorted([x for x in assignments if not x['submitted'] and x['due'] is not None and now<=x['due']<=now+14*86400],key=lambda x:x['due'])
        overdue=sorted([x for x in assignments if not x['submitted'] and x['due'] is not None and now-30*86400<=x['due']<now],key=lambda x:x['due'])
        return {**{k:v for k,v in result.items() if internal or k!='assignments'},'connected':connected,'state':view['state'],'updated':view['updated'],'error':view['error'],
            'upcoming':upcoming,'overdue':overdue,'undated':[x for x in assignments if not x['submitted'] and x['due'] is None],
            'briefing':f'{len(upcoming)} upcoming assignments in 14 days; {len(overdue)} unsubmitted past-due items in the last 30 days.' if view['updated'] else 'Connect Canvas to build your daily class briefing.',
            'summary_kind':'Factual Canvas briefing · not AI','refresh_seconds':900,'default_url':'https://njit.instructure.com'}
