"""Bounded HTTPS transport: no redirects, proxies, private DNS targets or raw error text."""
import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urlencode, urlsplit


class ProviderError(Exception):
    def __init__(self, code=503):
        self.code = code
        super().__init__({401: 'Reconnect this account.', 403: 'Provider permission or administrator approval required.',
                          429: 'Provider rate limit reached; cached data is retained.',
                          400: 'Provider rejected the request; check configuration.'}.get(code,
                          'Provider unavailable; cached data is retained.'))


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=15, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class Transport:
    def request(self, url, *, hosts, form=None, payload=None, bearer=None, raw=False,
                accepted=(200,), mcp=False, session=None, with_headers=False, method=None):
        p = urlsplit(url)
        if (p.scheme != 'https' or p.hostname not in hosts or p.username or p.password
                or p.port not in (None, 443) or p.fragment):
            raise ValueError('Unapproved provider URL.')
        try:
            addresses = [r[4][0] for r in socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)]
            if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
                raise ValueError('Provider DNS must resolve only to public addresses.')
            connection = PinnedHTTPS(p.hostname, addresses[0])
            headers = {'Accept': 'application/json, text/event-stream' if mcp else 'application/json',
                       'User-Agent': 'Litai/1.0 (private personal dashboard)'}
            if mcp:
                headers['MCP-Protocol-Version'] = '2025-03-26'
                if session:
                    headers['Mcp-Session-Id'] = session
            data = None
            if form is not None:
                data = urlencode(form).encode()
                headers['Content-Type'] = 'application/x-www-form-urlencoded'
            if payload is not None:
                data = json.dumps(payload).encode()
                headers['Content-Type'] = 'application/json'
            if bearer:
                headers['Authorization'] = 'Bearer ' + bearer
            try:
                verb = method or ('POST' if data is not None else 'GET')
                if verb not in ('GET','POST','PATCH'): raise ValueError('Unapproved provider method.')
                connection.request(verb, p.path + ('?' + p.query if p.query else ''), data, headers)
                response = connection.getresponse()
                if response.status not in accepted:
                    raise ProviderError(response.status)
                response_headers = {k.lower():v for k,v in response.getheaders()} if with_headers else {}
                if mcp and response.headers.get_content_type() == 'text/event-stream':
                    data_lines, count, result = [], 0, None
                    while count < 2_000_000:
                        line = response.readline(65_537)
                        if not line or len(line) > 65_536:
                            raise ProviderError()
                        count += len(line)
                        if line.startswith(b'data:'):
                            data_lines.append(line[5:].strip())
                        elif not line.strip() and data_lines:
                            message = json.loads(b'\n'.join(data_lines)); data_lines = []
                            if message.get('id') == payload.get('id'):
                                result = message
                                break
                    if result is None:
                        raise ProviderError()
                else:
                    body = response.read(2_000_001)
                    if len(body) > 2_000_000:
                        raise ProviderError()
                    result = body if raw else json.loads(body) if body else {}
                return (result, response_headers) if with_headers else result
            finally:
                connection.close()
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
            raise ProviderError() from None
