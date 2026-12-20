import json, os, secrets, threading, time, mimetypes
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
from datetime import datetime, timezone
from . import __version__, cdp, engine
from .store import ProfileStore, atomic_json, secure_dir

class ProcessManager:
    def __init__(self, store, cdp_manager=None):
        self.store = store
        self.cdp = cdp_manager or cdp.CDPManager()
        self.children = {}
        self.lock = threading.RLock()
        self.log_handles = {}

    def _reap(self):
        with self.lock:
            dead = []
            for pid, proc in self.children.items():
                if proc.poll() is not None:
                    dead.append(pid)
            for pid in dead:
                self.children.pop(pid, None)
                self.cdp.drop(pid)
                h = self.log_handles.pop(pid, None)
                if h:
                    h.close()

    def status(self, pid):
        self._reap()
        with self.lock:
            p = self.children.get(pid)
            if not p:
                return {"status":"stopped", "pid":None, "uptime_seconds":None}
            return {"status":"running", "pid":p.pid,
                    "uptime_seconds":round(time.time()-getattr(p, "_nexus_started", time.time()))}

    def start(self, pid):
        import subprocess
        self._reap()
        with self.lock:
            if pid in self.children:
                raise RuntimeError("profile is already running")
            profile = self.store.get(pid)
            cfg = self.store.config()
            engine_cfg = cfg.get("engine", {})
            executable = engine_cfg.get("executable") or os.environ.get("NEXUS_ENGINE", "")
            if not executable:
                raise RuntimeError("engine executable is not configured")
            args, overrides = engine.build_launch(engine_cfg, profile, self.store.profile_dir(pid))
            env = os.environ.copy()
            env.update(overrides)
            log = self.store.profile_dir(pid) / "Logs" / "engine.log"
            handle = open(log, "ab", buffering=0)
            proc = subprocess.Popen([executable, *args], cwd=str(self.store.profile_dir(pid)),
                                    stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
                                    env=env, close_fds=(os.name != "nt"))
            proc._nexus_started = time.time()
            self.children[pid] = proc
            self.log_handles[pid] = handle
            return {"status":"running", "pid":proc.pid}

    def stop(self, pid):
        self._reap()
        with self.lock:
            proc = self.children.get(pid)
            if not proc:
                raise RuntimeError("profile is not running")
            proc.terminate()
        self.cdp.drop(pid)
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
            proc.wait(timeout=3)
        with self.lock:
            self.children.pop(pid, None)
            h = self.log_handles.pop(pid, None)
            if h:
                h.close()
        return {"status":"stopped", "pid":None}

    def shutdown(self):
        with self.lock:
            ids = list(self.children)
        for pid in ids:
            try: self.stop(pid)
            except Exception: pass

class NexusHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

class Handler(BaseHTTPRequestHandler):
    server_version = "NEXUS/" + __version__
    def log_message(self, fmt, *args):
        # Keep access logs free of query strings and request bodies.
        print("[nexus]", self.address_string(), self.command, self.path.split("?")[0])

    def _json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _auth(self):
        expected = "Bearer " + self.server.token
        got = self.headers.get("Authorization", "")
        return secrets.compare_digest(got, expected)

    def _body(self):
        n = int(self.headers.get("Content-Length", "0"))
        if n > 110_000_000:
            raise ValueError("request body too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def _pid(self, path):
        return unquote(path.split("/")[3])

    def _running(self, pid):
        if self.server.manager.status(pid)["status"] != "running":
            raise RuntimeError("profile is not running")
        return self.server.store.get(pid)

    def _tab_action(self, path, body):
        """POST /api/profiles/{id}/tabs                      {url}  open
           POST /api/profiles/{id}/tabs/{tab}/{action}       close|activate|reload|navigate {url}"""
        parts = path.strip("/").split("/")
        pid = unquote(parts[2])
        p = self._running(pid)
        m, args = self.server.manager.cdp, (pid, p["cdp_port"], p["cdp_token"])
        m.set_emulation(pid, p.get("fingerprint") or {})
        try:
            if len(parts) == 4:
                return self._json(201, m.open(*args, body.get("url") or "about:blank"))
            if len(parts) == 6:
                tid, action = unquote(parts[4]), parts[5]
                if action == "close": return self._json(200, m.close_tab(*args, tid))
                if action == "activate": return self._json(200, m.activate(*args, tid))
                if action == "reload": return self._json(200, m.reload(*args, tid))
                if action == "navigate": return self._json(200, m.navigate(*args, tid, body.get("url", "")))
            return self._json(404, {"error": "not found"})
        except (OSError, EOFError) as e:
            return self._json(502, {"error": "engine CDP not reachable: " + str(e)})
        except cdp.CDPError as e:
            return self._json(400, {"error": str(e)})

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            return self._static("index.html")
        if path.startswith("/assets/"):
            return self._static(path.removeprefix("/assets/"))
        if not self._auth():
            return self._json(401, {"error":"unauthorized"})
        try:
            if path == "/api/health":
                return self._json(200, {"ok":True, "version":__version__, "engine_configured":bool(self.server.store.config().get("engine",{}).get("executable"))})
            if path == "/api/state":
                rows = self.server.store.list()
                for row in rows:
                    row.pop("cdp_token", None)
                    row.update(self.server.manager.status(row["id"]))
                    row["engine_settings"] = engine.settings_report(row)
                return self._json(200, {"profiles":rows, "config":self.server.store.config()})
            if path.startswith("/api/profiles/") and path.endswith("/engine"):
                pid = self._pid(path)
                p = self.server.store.get(pid)
                args, env = engine.build_launch(self.server.store.config().get("engine", {}), p, self.server.store.profile_dir(pid))
                safe_env = {k: ("***" if k in ("OBSCURA_CDP_TOKEN", "OBSCURA_PROXY") else v) for k, v in env.items()}
                return self._json(200, {"settings": engine.settings_report(p), "args": args, "env": safe_env})
            if path.startswith("/api/profiles/") and path.endswith("/tabs"):
                pid = self._pid(path)
                p = self._running(pid)
                try:
                    tabs = self.server.manager.cdp.tabs(pid, p["cdp_port"], p["cdp_token"])
                except (OSError, EOFError, cdp.CDPError) as e:
                    return self._json(502, {"error": "engine CDP not reachable: " + str(e)})
                return self._json(200, {"cdp_port": p["cdp_port"], "connected": True, "tabs": tabs})
            if path.startswith("/api/profiles/") and path.endswith("/logs"):
                pid = self._pid(path)
                log = self.server.store.profile_dir(pid) / "Logs" / "engine.log"
                content = log.read_text("utf-8", errors="replace")[-50000:] if log.exists() else ""
                return self._json(200, {"log":content})
            if path.startswith("/api/profiles/"):
                return self._json(200, self.server.store.get(self._pid(path)))
            return self._json(404, {"error":"not found"})
        except FileNotFoundError as e:
            return self._json(404, {"error":str(e)})
        except Exception as e:
            return self._json(400, {"error":str(e)})

    def _static(self, name):
        base = Path(__file__).resolve().parents[2] / "ui"
        p = (base / name).resolve()
        if base.resolve() not in p.parents:
            return self._json(404, {"error":"not found"})
        if not p.is_file():
            return self._json(404, {"error":"not found"})
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(p))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self._auth():
            return self._json(401, {"error":"unauthorized"})
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/profiles":
                p = self.server.store.create(body.get("name",""), body.get("fingerprint"), body)
                return self._json(201, p)
            if path == "/api/import":
                import base64, tempfile
                raw = base64.b64decode(body.get("archive_base64",""), validate=True)
                if len(raw) > 100_000_000: raise ValueError("archive too large")
                fd, tmp = tempfile.mkstemp(suffix=".zip", dir=str(self.server.store.root))
                os.close(fd)
                try:
                    Path(tmp).write_bytes(raw)
                    p = self.server.store.import_profile(tmp, body.get("name"))
                finally:
                    Path(tmp).unlink(missing_ok=True)
                return self._json(201, p)
            if path.startswith("/api/profiles/") and len(path.strip("/").split("/")) in (4, 6) and path.strip("/").split("/")[3] == "tabs":
                return self._tab_action(path, body)
            if path.startswith("/api/profiles/") and path.endswith("/start"):
                return self._json(200, self.server.manager.start(self._pid(path)))
            if path.startswith("/api/profiles/") and path.endswith("/stop"):
                return self._json(200, self.server.manager.stop(self._pid(path)))
            if path.startswith("/api/profiles/") and path.endswith("/clone"):
                return self._json(201, self.server.store.clone(self._pid(path), body.get("name","")))
            if path.startswith("/api/profiles/") and path.endswith("/export"):
                import base64, tempfile
                fd, tmp = tempfile.mkstemp(suffix=".zip", dir=str(self.server.store.root))
                os.close(fd)
                try:
                    self.server.store.export_profile(self._pid(path), tmp)
                    encoded = base64.b64encode(Path(tmp).read_bytes()).decode()
                finally:
                    Path(tmp).unlink(missing_ok=True)
                return self._json(200, {"filename":"nexus-profile.zip","archive_base64":encoded})
            return self._json(404, {"error":"not found"})
        except Exception as e:
            return self._json(400, {"error":str(e)})

    def do_PATCH(self):
        if not self._auth():
            return self._json(401, {"error":"unauthorized"})
        path = urlparse(self.path).path
        try:
            if not path.startswith("/api/profiles/"):
                return self._json(404, {"error":"not found"})
            pid = self._pid(path)
            p = self.server.store.get(pid)
            patch = self._body()
            if "id" in patch and patch["id"] != pid:
                raise ValueError("profile id is immutable")
            p.update({k:v for k,v in patch.items() if k not in ("id","created_at","cdp_token","cdp_port")})
            self.server.store.save_profile(p)
            return self._json(200, p)
        except Exception as e:
            return self._json(400, {"error":str(e)})

    def do_DELETE(self):
        if not self._auth():
            return self._json(401, {"error":"unauthorized"})
        path = urlparse(self.path).path
        try:
            if not path.startswith("/api/profiles/"):
                return self._json(404, {"error":"not found"})
            pid = self._pid(path)
            if self.server.manager.status(pid)["status"] == "running":
                raise RuntimeError("stop profile before deleting it")
            self.server.store.delete(pid)
            return self._json(200, {"deleted":True})
        except Exception as e:
            return self._json(400, {"error":str(e)})

def ensure_token(root):
    """Return (token, created). The file is created 0600 atomically (O_EXCL),
    so there is never a moment where another user can read it."""
    token_file = root / "control.token"
    if token_file.exists():
        return token_file.read_text().strip(), False
    token = secrets.token_urlsafe(36)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(token_file, flags, 0o600)
    except FileExistsError:
        return token_file.read_text().strip(), False
    with os.fdopen(fd, "w") as f:
        f.write(token + "\n")
    return token, True

def serve(root=None, host="127.0.0.1", port=None):
    root = Path(root or Path.home()/".nexus-browser").expanduser()
    secure_dir(root)
    store = ProfileStore(root)
    cfg = store.config()
    host = "127.0.0.1"  # hard pin; never accept remote bind
    port = int(port or cfg.get("server",{}).get("port",8765))
    token, created = ensure_token(root)
    server = NexusHTTPServer((host, port), Handler)
    server.store = store
    server.manager = ProcessManager(store)
    server.token = token
    print(f"NEXUS control plane: http://{host}:{port}")
    if created:
        print(f"First-run bearer token (store securely): {token}")
    else:
        print(f"Bearer token file: {root/'control.token'}")
    print("Loopback-only listener. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.manager.shutdown()
        server.manager.cdp.drop_all()
        server.server_close()
