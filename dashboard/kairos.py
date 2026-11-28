"""Authenticated Mount Olympus bridge to the loopback-only Kairos service."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PREFIX = '/kairos'
UPSTREAM = 'http://127.0.0.1:4317'
MAX_BODY = 7 * 1024 * 1024  # A 5 MiB PDF encoded as JSON/base64.
MAX_RESPONSE = 12 * 1024 * 1024
GET = {
    '/api/automation/state',
    '/', '/setup', '/app.js', '/styles.css', '/setup.js', '/setup.css',
    '/automation.js', '/automation.css',
    '/api/setup/state', '/api/state', '/api/applications/state', '/api/needs-you',
    '/api/history/state', '/api/history/preflight', '/api/gmail/state',
    '/api/gmail/resume', '/api/gmail/tailor-output', '/api/gmail/job-debug',
}
POST = {
    '/api/automation/configure', '/api/automation/pause', '/api/automation/retry',
    '/api/automation/reconcile',
    '/api/setup/profile', '/api/setup/resume', '/api/setup/gmail-client',
    '/api/setup/openai/connect', '/api/setup/openai/check', '/api/setup/desktop-password',
    '/api/gmail/connect', '/api/gmail/disconnect', '/api/gmail/sync',
    '/api/gmail/review-pause', '/api/gmail/assess-application', '/api/gmail/filter',
    '/api/gmail/tailor-job', '/api/gmail/tailor', '/api/gmail/tailor-pause',
    '/api/gmail/tailor-retry', '/api/applications/start', '/api/applications/stop',
    '/api/history/mark-applied', '/api/history/import', '/api/notifications/test',
    '/api/run', '/api/signin/open', '/api/signin/finish', '/api/signin/save',
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def allowed(path, method):
    if path in (GET if method == 'GET' else POST):
        return True
    if method == 'POST':
        return bool(re.fullmatch(r'/api/needs-you/[a-f0-9]{64}/(answers|notify|resolve)', path))
    return bool(re.fullmatch(r'/output/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.[A-Za-z0-9]+', path))


def serve(handler):
    """Called only after Handler.authorized() checks login, host and Funnel."""
    if handler.server.authorization is None:
        handler.json(503, {'error': 'Kairos is available on the signed-in live dashboard.'})
        return
    target = urlsplit(handler.path[len(PREFIX):] or '/')
    if (target.scheme or target.netloc or len(handler.path) > 4096
            or not allowed(target.path, handler.command)):
        handler.json(404, {'error': 'Unknown Kairos route.'})
        return
    body = None
    if handler.command == 'POST':
        # Check the external origin before replacing it for the loopback app.
        if (handler.headers.get('Origin') != handler.expected_origin()
                or handler.headers.get_content_type() != 'application/json'
                or handler.headers.get('Transfer-Encoding')):
            handler.json(403, {'error': 'Use the Mount Olympus page to update Kairos.'})
            return
        length = handler.headers.get('Content-Length', '')
        if not re.fullmatch(r'[0-9]{1,8}', length) or not 0 < int(length) <= MAX_BODY:
            handler.json(413, {'error': 'Choose a PDF under 5 MB or a smaller request.'})
            return
        try:
            body = handler.rfile.read(int(length))
            if len(body) != int(length) or not isinstance(json.loads(body), dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            handler.json(400, {'error': 'Send a complete JSON object.'})
            return
    # Never forward Olympus passwords, cookies, proxy headers or caller hosts.
    request = Request(UPSTREAM + target.path + ('?' + target.query if target.query else ''),
                      data=body, method=handler.command,
                      headers={'Content-Type': 'application/json', 'Origin': UPSTREAM})
    try:
        try:
            response = build_opener(NoRedirect()).open(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            if 300 <= response.status < 400:
                raise ValueError('Unexpected upstream redirect')
            data = response.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                raise ValueError('Response too large')
            mime = response.headers.get_content_type()
            handler.send(response.status, data, mime)
    except (OSError, URLError, ValueError):
        handler.json(503, {'error': 'Kairos is unavailable. Check its homelab service and try again.'})
