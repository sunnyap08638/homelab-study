"""Mount Olympus authenticated route bridge (called only after its existing guards)."""
from http.cookies import SimpleCookie
import re
from urllib.parse import parse_qs, urlsplit

from .net import ProviderError


def _serve_get(handler):
    app = getattr(handler.server, 'litai', None)
    if app is None:
        handler.json(503, {'error':'Litai is not enabled in this process. See dashboard/litai/README.md.'})
        return
    path = urlsplit(handler.path)
    if path.path == '/api/litai/snapshot' and not path.query:
        handler.json(200, app.snapshot())
    elif path.path == '/api/litai/oauth/launch':
        try:
            url,binding=app.launch_connection(parse_qs(path.query),handler.expected_origin())
            secure='; Secure' if handler.expected_origin().startswith('https://') else ''
            handler.send(303,b'', 'text/plain',Location=url, Set_Cookie='litai_oauth='+binding+
                '; Path=/api/litai/oauth/; HttpOnly; SameSite=Lax; Max-Age=600'+secure)
        except Exception:
            handler.json(400,{'error':'Connection launch expired or provider setup is needed. Return to Mount Olympus and try again.'})
    elif match := re.fullmatch(r'/api/litai/oauth/(gmail|microsoft|robinhood|google_calendar)/callback', path.path):
        try:
            cookies = SimpleCookie(handler.headers.get('Cookie', ''))
            binding = cookies.get('litai_oauth')
            native=app.oauth_finish(match[1], parse_qs(path.query), binding.value if binding else '', handler.expected_origin())
            handler.send(303, b'', 'text/plain', Location='mountolympus://oauth-complete?result=success' if native else '/#litai',
                         Set_Cookie='litai_oauth=; Path=/api/litai/oauth/; HttpOnly; SameSite=Lax; Max-Age=0')
        except Exception:
            # No provider errors, authorization codes, query strings or secrets in responses/logs.
            handler.json(400, {'error':'Provider connection failed or approval is required. Return to Litai and connect again.'})
    else:
        handler.json(404, {'error':'Litai endpoint not found.'})


def _serve_post(handler, body):
    app = getattr(handler.server, 'litai', None)
    if app is None:
        handler.json(503, {'error':'Litai is not enabled in this process.'})
        return
    if handler.path == '/api/litai/settings':
        handler.json(200, app.save_settings(body))
    elif handler.path == '/api/litai/refresh':
        app.event.set()
        handler.json(202, {'message':'Refresh queued. Cached providers refresh when due; request budgets still apply.'})
    elif handler.path == '/api/litai/commute/settings':
        handler.json(200, app.commute.save(body))
    elif handler.path == '/api/litai/commute/refresh':
        handler.json(202, app.commute.refresh_now(body))
    elif handler.path == '/api/litai/connections/tomtom':
        handler.json(200, app.save_tomtom_key(body))
    elif handler.path == '/api/litai/holdings/settings':
        handler.json(200, app.save_holdings(body))
    elif handler.path == '/api/litai/market/settings':
        handler.json(200, app.save_market(body))
    elif handler.path == '/api/litai/classes/connect':
        handler.json(200, app.canvas.connect(body))
    elif handler.path == '/api/litai/calendar/settings':
        handler.json(200, app.calendar.select(body))
    elif handler.path == '/api/litai/email/read-policy':
        handler.json(200, app.save_mail_policy(body))
    elif handler.path == '/api/litai/email/open':
        handler.json(200, app.open_email(body))
    elif handler.path == '/api/litai/classes/disconnect':
        handler.json(200, app.canvas.disconnect())
    elif handler.path == '/api/litai/connections/google-client':
        handler.json(200, app.save_google_client(body))
    elif handler.path == '/api/litai/connections/prepare':
        handler.json(200, app.prepare_connection(body,handler.expected_origin()))
    elif handler.path == '/api/litai/connections/start':
        if set(body)-{'provider','label','permission_mode'}: raise ValueError('Unexpected connection fields.')
        url, binding = app.oauth_start(body.get('provider'), body.get('label'), handler.expected_origin(),permission_mode=body.get('permission_mode','readonly'))
        secure = '; Secure' if handler.expected_origin().startswith('https://') else ''
        handler.json(200, {'url':url}, Set_Cookie='litai_oauth='+binding+
                     '; Path=/api/litai/oauth/; HttpOnly; SameSite=Lax; Max-Age=600'+secure)
    elif handler.path == '/api/litai/connections/disconnect':
        account_id = body.get('id')
        if not isinstance(account_id,str) or not re.fullmatch(r'[a-f0-9]{32}',account_id):
            raise ValueError('Invalid account ID.')
        app.disconnect(account_id)
        handler.json(200, {'message':'Account and cached previews removed from Litai. Revoke access at the provider to invalidate its grant.'})
    else:
        handler.json(404, {'error':'Litai endpoint not found.'})


def serve_get(handler):
    try:
        _serve_get(handler)
    except Exception:
        handler.json(503, {'error':'Litai is temporarily unavailable. Existing dashboard services remain independent.'})


def serve_post(handler,body):
    try:
        _serve_post(handler,body)
    except ValueError:
        raise  # Mount Olympus returns a bounded validation error with HTTP 400.
    except ProviderError:
        handler.json(503, {'error':'Provider connection unavailable. Check setup and try again; no credentials were exposed.'})
    except Exception:
        handler.json(503, {'error':'Litai could not complete this request. Cached data is retained.'})
