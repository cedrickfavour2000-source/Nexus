"""Stand-in for `obscura serve` used by tests: answers /json/list with Bearer auth."""
import json, os, sys
from http.server import HTTPServer, BaseHTTPRequestHandler
port = int(sys.argv[sys.argv.index("--port") + 1])
token = os.environ.get("OBSCURA_CDP_TOKEN", "")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer " + token:
            self.send_response(401); self.end_headers(); return
        body = json.dumps([{"id": "T1", "type": "page", "title": "Example", "url": "https://example.com/",
                            "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/T1"}]).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
HTTPServer(("127.0.0.1", port), H).serve_forever()
