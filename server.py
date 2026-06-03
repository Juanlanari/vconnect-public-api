#!/usr/bin/env python3
"""
Local server — no dependencies beyond Python 3.
Serves static files and handles /api/proxy to re-direct try requests to correct Vconnect endpoints

Usage:
    python3 server.py          # default port 3000
    python3 server.py 8080     # custom port
"""
import http.server
import urllib.parse
import urllib.request
import urllib.error
import json
import sys


PORT = 3000

SKIP_HEADERS = {'host', 'connection', 'content-length', 'transfer-encoding'}


class Handler(http.server.SimpleHTTPRequestHandler):

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/api/proxy'):
            self._error(405, 'Only POST is accepted on /api/proxy')
        else:
            super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/proxy'):
            self._proxy('POST')
        else:
            self.send_response(405)
            self.end_headers()

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, PATCH, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Requested-With')

    def _proxy(self, method):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        raw_url = (params.get('url') or params.get('scalar_url') or [None])[0]
        if not raw_url:
            self._error(400, 'Missing target URL')
            return

        try:
            target = urllib.parse.urlparse(urllib.parse.unquote(raw_url))
            segments = [s for s in target.path.split('/') if s]
            idx = next((i for i, s in enumerate(segments) if s in ('command', 'event')), -1)
            if idx == -1:
                self._error(400, 'No /command or /event found in path')
                return

            real_url = f"{target.scheme}://{target.netloc}/{'/'.join(segments[:idx + 1])}"

            headers = {k: v for k, v in self.headers.items() if k.lower() not in SKIP_HEADERS}
            headers['Content-Type'] = 'application/json'

            body = None
            if method not in ('GET', 'HEAD'):
                length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(length) if length else None

            req = urllib.request.Request(real_url, data=body, headers=headers, method=method)
            with urllib.request.urlopen(req) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self._cors()
                self.send_header('Content-Type', resp.headers.get('Content-Type', 'application/json'))
                self.end_headers()
                self.wfile.write(data)

        except urllib.error.HTTPError as e:
            data = e.read()
            self.send_response(e.code)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(data)

        except Exception as e:
            self._error(500, str(e))

    def _error(self, code, message):
        body = json.dumps({'error': message}).encode()
        self.send_response(code)
        self._cors()
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} — {fmt % args}")


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    with http.server.ThreadingHTTPServer(('', port), Handler) as httpd:
        print(f"\nVConnect API Docs: http://localhost:{port}")
        print("  Ctrl+C to stop\n")
        httpd.serve_forever()
