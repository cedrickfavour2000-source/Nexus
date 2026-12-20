"""Stdlib CDP client for running profiles.

Obscura facts (pinned d72fb833):
  * HTTP discovery: /json, /json/list, /json/version, /json/protocol only
    (crates/obscura-cdp/src/server.rs ~1226). No /json/new|close|activate.
  * WebSocket endpoint /devtools/browser, Bearer auth on the upgrade request
    (server.rs bearer_authorized ~98) and Host must match the bind address.
  * Target.getTargets / createTarget / attachToTarget(flatten) / closeTarget /
    activateTarget (domains/target.rs 47-248), Page.navigate / Page.reload
    (domains/page.rs ~1508/1515), routed by flat "sessionId".
  * Pages belong to the CDP connection that created them, so NEXUS keeps ONE
    persistent connection per running profile (CDPManager). Tabs live as long
    as that connection. If it drops, NEXUS reconnects on the next call; tabs
    owned by the dropped connection are gone (engine behaviour).
"""
import base64, json, os, socket, struct, threading, urllib.request


# ---------------------------------------------------------------- discovery
def _get(port, path, token, timeout=3):
    req = urllib.request.Request(f"http://127.0.0.1:{int(port)}{path}")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "null")


def version(port, token):
    return _get(port, "/json/version", token)


def list_targets(port, token):
    data = _get(port, "/json/list", token)
    return [
        {k: t.get(k) for k in ("id", "type", "title", "url", "webSocketDebuggerUrl")}
        for t in (data or [])
    ]


# ---------------------------------------------------------------- websocket
class CDPError(RuntimeError):
    pass


class WebSocket:
    """Minimal RFC 6455 client: text frames, fragmentation, ping/pong, close."""

    def __init__(self, host, port, path, headers=None, timeout=5):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        lines = [f"GET {path} HTTP/1.1", f"Host: {host}:{port}", "Upgrade: websocket",
                 "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
        for k, v in (headers or {}).items():
            lines.append(f"{k}: {v}")
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CDPError("connection closed during handshake")
            head += chunk
            if len(head) > 65536:
                raise CDPError("handshake too large")
        head, self._buf = head.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            raise CDPError("websocket upgrade refused: " + status)
        self.sock.settimeout(None)
        self.wlock = threading.Lock()
        self.closed = False

    def _read(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("websocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send_frame(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self.wlock:
            self.sock.sendall(hdr + mask + masked)

    def send_text(self, text):
        if self.closed:
            raise EOFError("websocket closed")
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self):
        parts = []
        while True:
            b1, b2 = self._read(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:
                self._send_frame(0xA, data); continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                self.closed = True
                raise EOFError("websocket closed by peer")
            parts.append(data)
            if fin:
                return b"".join(parts).decode("utf-8")

    def close(self):
        if not self.closed:
            self.closed = True
            try: self._send_frame(0x8, b"")
            except OSError: pass
        try: self.sock.close()
        except OSError: pass


# ---------------------------------------------------------------- CDP session
class CDPConnection:
    def __init__(self, port, token, timeout=10):
        headers = {"Authorization": "Bearer " + token} if token else {}
        self.ws = WebSocket("127.0.0.1", int(port), "/devtools/browser", headers)
        self.timeout = timeout
        self.next_id = 0
        self.pending = {}
        self.lock = threading.Lock()
        self.sessions = {}   # targetId -> sessionId
        self.alive = True
        self.reader = threading.Thread(target=self._loop, daemon=True)
        self.reader.start()

    def _loop(self):
        try:
            while True:
                msg = json.loads(self.ws.recv_text())
                if "id" in msg:
                    with self.lock:
                        slot = self.pending.pop(msg["id"], None)
                    if slot:
                        slot[1] = msg; slot[0].set()
                elif msg.get("method") in ("Target.targetDestroyed", "Target.detachedFromTarget"):
                    p = msg.get("params", {})
                    tid = p.get("targetId")
                    with self.lock:
                        if tid: self.sessions.pop(tid, None)
                        sid = p.get("sessionId")
                        for k, v in list(self.sessions.items()):
                            if v == sid: self.sessions.pop(k, None)
        except (EOFError, OSError, ValueError):
            pass
        finally:
            self.alive = False
            with self.lock:
                waiting = list(self.pending.values()); self.pending.clear()
            for slot in waiting:
                slot[1] = {"error": {"message": "CDP connection lost"}}; slot[0].set()

    def call(self, method, params=None, session_id=None):
        if not self.alive:
            raise EOFError("CDP connection lost")
        with self.lock:
            self.next_id += 1
            mid = self.next_id
            slot = [threading.Event(), None]
            self.pending[mid] = slot
        msg = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        try:
            self.ws.send_text(json.dumps(msg))
        except (OSError, EOFError):
            self.alive = False
            with self.lock: self.pending.pop(mid, None)
            raise
        if not slot[0].wait(self.timeout):
            with self.lock: self.pending.pop(mid, None)
            raise CDPError(f"{method} timed out")
        res = slot[1]
        if "error" in res:
            if not self.alive:
                raise EOFError(res["error"].get("message", "CDP connection lost"))
            raise CDPError(f"{method}: {res['error'].get('message', res['error'])}")
        return res.get("result", {})

    def session(self, target_id):
        with self.lock:
            sid = self.sessions.get(target_id)
        if sid:
            return sid
        sid = self.call("Target.attachToTarget", {"targetId": target_id, "flatten": True})["sessionId"]
        with self.lock:
            self.sessions[target_id] = sid
        self.apply_emulation(sid)
        return sid

    def apply_emulation(self, sid):
        """Apply the profile's per-page settings (language, viewport, media)
        on first attach. Upstream exposes these only as CDP Emulation calls
        (crates/obscura-cdp/src/domains/emulation.rs), not as process flags."""
        self.applied = getattr(self, "applied", {})
        for method, params in emulation_calls(getattr(self, "emulation", None) or {}):
            try:
                self.call(method, params, sid)
                self.applied[method] = "ok"
            except CDPError as e:
                self.applied[method] = "error: %s" % e

    def close(self):
        self.alive = False
        self.ws.close()


def accept_language(langs):
    """["en-US","en","fr"] -> "en-US,en;q=0.9,fr;q=0.8" (Chrome-style q-values)."""
    out = []
    for i, l in enumerate([x for x in langs if x][:10]):
        out.append(l if i == 0 else "%s;q=%.1f" % (l, max(0.1, 1 - i / 10)))
    return ",".join(out)


def emulation_calls(fp):
    calls = []
    langs = fp.get("languages") or ([fp["language"]] if fp.get("language") else [])
    if langs:
        calls.append(("Emulation.setUserAgentOverride", {"userAgent": "", "acceptLanguage": accept_language(langs)}))
    if fp.get("language"):
        calls.append(("Emulation.setLocaleOverride", {"locale": fp["language"]}))
    vp = fp.get("viewport") or {}
    if vp.get("width") and vp.get("height"):
        calls.append(("Emulation.setDeviceMetricsOverride", {
            "width": int(vp["width"]), "height": int(vp["height"]),
            "deviceScaleFactor": float(vp.get("device_scale_factor") or 1.0),
            "mobile": bool(vp.get("mobile", False))}))
    feats = []
    if fp.get("color_scheme") in ("light", "dark"):
        feats.append({"name": "prefers-color-scheme", "value": fp["color_scheme"]})
    if fp.get("reduced_motion"):
        feats.append({"name": "prefers-reduced-motion", "value": "reduce"})
    if feats:
        calls.append(("Emulation.setEmulatedMedia", {"features": feats}))
    return calls


class CDPManager:
    """One persistent CDP connection per running profile."""

    def __init__(self):
        self.conns = {}
        self.lock = threading.Lock()

    def set_emulation(self, pid, fp):
        self.emulation = getattr(self, "emulation", {})
        self.emulation[pid] = fp or {}
        c = self.conns.get(pid)
        if c: c.emulation = self.emulation[pid]

    def _conn(self, pid, port, token):
        with self.lock:
            c = self.conns.get(pid)
            if c and c.alive:
                return c, False
            if c: c.close()
            c = CDPConnection(port, token)
            c.emulation = getattr(self, "emulation", {}).get(pid)
            self.conns[pid] = c
            return c, True

    def _run(self, pid, port, token, fn):
        conn, fresh = self._conn(pid, port, token)
        try:
            return fn(conn)
        except (EOFError, OSError):
            if fresh:
                raise
            conn, _ = self._conn(pid, port, token)   # reconnect once after a drop
            return fn(conn)

    def connected(self, pid):
        c = self.conns.get(pid)
        return bool(c and c.alive)

    def drop(self, pid):
        with self.lock:
            c = self.conns.pop(pid, None)
        if c: c.close()

    def drop_all(self):
        for pid in list(self.conns):
            self.drop(pid)

    # -- tab operations
    def tabs(self, pid, port, token):
        def f(c):
            infos = c.call("Target.getTargets").get("targetInfos", [])
            return [{"id": t.get("targetId"), "type": t.get("type"), "title": t.get("title"),
                     "url": t.get("url")} for t in infos if t.get("type", "page") == "page"]
        return self._run(pid, port, token, f)

    def open(self, pid, port, token, url):
        def f(c):
            tid = c.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            c.session(tid)  # attach + apply language/viewport before the first real load
            if url and url != "about:blank":
                c.call("Page.navigate", {"url": url}, c.session(tid))
            return {"id": tid}
        return self._run(pid, port, token, f)

    def close_tab(self, pid, port, token, tid):
        def f(c):
            c.call("Target.closeTarget", {"targetId": tid})
            with c.lock: c.sessions.pop(tid, None)
            return {"closed": True}
        return self._run(pid, port, token, f)

    def activate(self, pid, port, token, tid):
        return self._run(pid, port, token,
                         lambda c: (c.call("Target.activateTarget", {"targetId": tid}), {"activated": True})[1])

    def navigate(self, pid, port, token, tid, url):
        if not url:
            raise ValueError("url is required")
        return self._run(pid, port, token,
                         lambda c: c.call("Page.navigate", {"url": url}, c.session(tid)))

    def reload(self, pid, port, token, tid):
        return self._run(pid, port, token,
                         lambda c: (c.call("Page.reload", {}, c.session(tid)), {"reloaded": True})[1])
