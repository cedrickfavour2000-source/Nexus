"""Stand-in for `obscura serve` used by tests.

HTTP: /json/list (Bearer auth). WebSocket /devtools/browser (Bearer auth on the
upgrade) implementing the CDP subset NEXUS uses, with Obscura semantics: pages
belong to the connection that created them and die with it.
"""
import base64, hashlib, json, os, socketserver, struct, sys, threading

port = int(sys.argv[sys.argv.index("--port") + 1])
token = os.environ.get("OBSCURA_CDP_TOKEN", "")
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
counter = [0]
clock = threading.Lock()


def nid(prefix):
    with clock:
        counter[0] += 1
        return f"{prefix}{counter[0]}"


class H(socketserver.StreamRequestHandler):
    def read_frame(self):
        hdr = self.rfile.read(2)
        if len(hdr) < 2: raise EOFError
        op, n = hdr[0] & 0x0F, hdr[1] & 0x7F
        if n == 126: n = struct.unpack(">H", self.rfile.read(2))[0]
        elif n == 127: n = struct.unpack(">Q", self.rfile.read(8))[0]
        mask = self.rfile.read(4) if hdr[1] & 0x80 else b"\0\0\0\0"
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(n)))
        if op == 0x8: raise EOFError
        return data.decode()

    def send(self, obj):
        data = json.dumps(obj).encode()
        n = len(data)
        hdr = bytes([0x81]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536
                               else bytes([127]) + struct.pack(">Q", n))
        self.wfile.write(hdr + data); self.wfile.flush()

    def handle(self):
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            line = self.rfile.readline()
            if not line: return
            head += line
        lines = head.decode("latin-1").split("\r\n")
        path = lines[0].split(" ")[1]
        hdrs = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
        if hdrs.get("authorization") != "Bearer " + token:
            self.wfile.write(b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n"); return
        if path == "/devtools/browser" and hdrs.get("upgrade", "").lower() == "websocket":
            if hdrs.get("host") != f"127.0.0.1:{port}":
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n"); return
            acc = base64.b64encode(hashlib.sha1((hdrs["sec-websocket-key"] + GUID).encode()).digest()).decode()
            self.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                              f"Sec-WebSocket-Accept: {acc}\r\n\r\n").encode()); self.wfile.flush()
            return self.cdp()
        body = json.dumps([{"id": "page-1", "type": "page", "title": "", "url": "about:blank",
                            "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/page-1"}]).encode()
        self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)

    def cdp(self):
        pages, sessions = {}, {}   # this connection's pages: id -> {url,title}; sessionId -> targetId
        try:
            while True:
                m = json.loads(self.read_frame())
                meth, p, sid = m.get("method"), m.get("params", {}), m.get("sessionId")
                res, err = {}, None
                if meth == "Target.getTargets":
                    res = {"targetInfos": [{"targetId": k, "type": "page", "title": v["title"], "url": v["url"]}
                                           for k, v in pages.items()]}
                elif meth == "Target.createTarget":
                    t = nid("T"); pages[t] = {"url": p.get("url", "about:blank"), "title": "", "loads": 1}
                    res = {"targetId": t}
                elif meth == "Target.attachToTarget":
                    if p.get("targetId") not in pages: err = "No target with given id"
                    else:
                        s = nid("S"); sessions[s] = p["targetId"]; res = {"sessionId": s}
                elif meth == "Target.closeTarget":
                    t = p.get("targetId")
                    if t not in pages: err = "No target with given id"
                    else:
                        pages.pop(t)
                        for s in [s for s, v in sessions.items() if v == t]: sessions.pop(s)
                        res = {"success": True}
                        self.send({"method": "Target.targetDestroyed", "params": {"targetId": t}})
                elif meth == "Target.activateTarget":
                    if p.get("targetId") not in pages: err = "No target with given id"
                elif meth in ("Page.navigate", "Page.reload"):
                    t = sessions.get(sid)
                    if not t or t not in pages: err = "Session not found"
                    elif meth == "Page.navigate":
                        pages[t]["url"] = p["url"]; pages[t]["loads"] += 1; res = {"frameId": t}
                    else:
                        pages[t]["loads"] += 1
                        pages[t]["title"] = f"loads={pages[t]['loads']}"
                else:
                    err = f"'{meth}' wasn't found"
                out = {"id": m["id"]}
                if sid: out["sessionId"] = sid
                if err: out["error"] = {"code": -32000, "message": err}
                else: out["result"] = res
                self.send(out)
        except (EOFError, OSError, ValueError):
            pass


class S(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


S(("127.0.0.1", port), H).serve_forever()
