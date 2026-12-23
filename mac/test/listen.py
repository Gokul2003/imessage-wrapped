"""A small web server that says yes to everything, and writes down every visit. First line of the file: its two ports, the first for
an open view, the second for the app. At the second nobody may even knock: every connection counts, also one that asks for nothing."""
import base64, hashlib, http.server, re, socket, sys, threading
class H(http.server.BaseHTTPRequestHandler):
    def handle(self):       # what comes first: nothing at all, the start of an encrypted connection (it names the server, readable for all), or a request
        self.connection.settimeout(3)
        try: first = self.connection.recv(3000, socket.MSG_PEEK)
        except OSError: first = b''
        name = re.search(rb'([\w-]+)\.localhost', first) if first[:1] == b'\x16' else None
        if self.server is app or name: out.write((name[1].decode().replace('--', '/') if name else 'connection ' + repr(first[:40])) + '\n')
        if first and not name:
            try: super().handle()
            except OSError: pass
    def do_GET(self):
        out.write(self.path.lstrip('/') + '\n')
        if key := self.headers.get('Sec-WebSocket-Key'):
            self.send_response(101); self.send_header('Upgrade', 'websocket'); self.send_header('Connection', 'Upgrade')
            self.send_header('Sec-WebSocket-Accept', base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()); self.end_headers(); return
        image = self.path.endswith('image')
        body = base64.b64decode('R0lGODlhAQABAAAAACwAAAAAAQABAAA=') if image else b"<script>parent.postMessage('arrived', '*')</script>"
        self.send_response(200); self.send_header('Content-Type', 'image/gif' if image else 'text/html'); self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
out = open(sys.argv[1], 'a', buffering=1)
control, app = (http.server.ThreadingHTTPServer(('127.0.0.1', 0), H) for _ in range(2))
out.write(f'{control.server_port} {app.server_port}\n')
threading.Thread(target=control.serve_forever, daemon=True).start(); app.serve_forever()
