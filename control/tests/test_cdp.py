import sys, tempfile, unittest, time, socket
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus.store import ProfileStore
from nexus.server import ProcessManager
from nexus import cdp

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class CdpTabListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProfileStore(Path(self.tmp.name))
        cfg = self.store.config()
        cfg["engine"] = {"executable": sys.executable,
                         "args": [str(Path(__file__).with_name("fake_obscura.py")), "--port", "{cdp_port}"],
                         "environment": {}}
        self.store.save_config(cfg)
        self.profile = self.store.create("Tabs")
        self.profile["cdp_port"] = free_port()
        self.store.save_profile(self.profile)
        self.manager = ProcessManager(self.store)
    def tearDown(self):
        self.manager.shutdown(); self.tmp.cleanup()
    def test_lists_tabs_with_profile_token(self):
        self.manager.start(self.profile["id"])
        p = self.store.get(self.profile["id"])
        for _ in range(50):
            try:
                tabs = cdp.list_targets(p["cdp_port"], p["cdp_token"]); break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("fake engine never came up")
        self.assertEqual(tabs[0]["id"], "page-1")
        with self.assertRaises(OSError):
            cdp.list_targets(p["cdp_port"], "wrong-token")



def wait_up(p):
    for _ in range(50):
        try:
            cdp.list_targets(p["cdp_port"], p["cdp_token"]); return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("fake engine never came up")


class PersistentTabTests(CdpTabListTests):
    def setUp(self):
        super().setUp()
        self.manager.start(self.profile["id"])
        self.p = self.store.get(self.profile["id"])
        wait_up(self.p)
        self.args = (self.profile["id"], self.p["cdp_port"], self.p["cdp_token"])
        self.m = self.manager.cdp

    def test_lists_tabs_with_profile_token(self):
        pass

    def test_tab_lifecycle_persists_across_calls(self):
        a = self.m.open(*self.args, "https://example.com/")["id"]
        b = self.m.open(*self.args, "about:blank")["id"]
        ids = [t["id"] for t in self.m.tabs(*self.args)]
        self.assertEqual(ids, [a, b])            # both alive: connection persisted
        self.m.navigate(*self.args, b, "https://example.org/")
        self.m.reload(*self.args, b)
        self.assertEqual(self.m.activate(*self.args, a), {"activated": True})
        tabs = {t["id"]: t for t in self.m.tabs(*self.args)}
        self.assertEqual(tabs[b]["url"], "https://example.org/")
        self.assertEqual(tabs[b]["title"], "loads=3")
        self.assertEqual(self.m.close_tab(*self.args, a), {"closed": True})
        self.assertEqual([t["id"] for t in self.m.tabs(*self.args)], [b])
        with self.assertRaises(cdp.CDPError):
            self.m.close_tab(*self.args, a)
        with self.assertRaises(ValueError):
            self.m.navigate(*self.args, b, "")

    def test_wrong_token_refused(self):
        with self.assertRaises(cdp.CDPError):
            cdp.CDPConnection(self.p["cdp_port"], "x" * 40)

    def test_reconnects_after_drop(self):
        self.m.open(*self.args, "about:blank")
        self.m.conns[self.profile["id"]].ws.sock.close()     # simulate a dropped socket
        for _ in range(50):
            if not self.m.connected(self.profile["id"]): break
            time.sleep(0.05)
        self.assertEqual(self.m.tabs(*self.args), [])         # fresh connection; old tabs died with it
        self.assertTrue(self.m.connected(self.profile["id"]))

    def test_stop_closes_connection(self):
        self.m.open(*self.args, "about:blank")
        self.assertTrue(self.m.connected(self.profile["id"]))
        self.manager.stop(self.profile["id"])
        self.assertFalse(self.m.connected(self.profile["id"]))
        self.assertNotIn(self.profile["id"], self.m.conns)


class TabApiTests(unittest.TestCase):
    """End-to-end through the HTTP control plane."""
    def setUp(self):
        import threading, json, urllib.request
        from nexus import server as srv
        self.json, self.urlreq = json, urllib.request
        self.tmp = tempfile.TemporaryDirectory()
        store = ProfileStore(Path(self.tmp.name))
        cfg = store.config()
        cfg["engine"] = {"executable": sys.executable,
                         "args": [str(Path(__file__).with_name("fake_obscura.py")), "--port", "{cdp_port}"],
                         "environment": {}}
        store.save_config(cfg)
        prof = store.create("Api"); prof["cdp_port"] = free_port(); store.save_profile(prof)
        self.pid = prof["id"]
        self.httpd = srv.NexusHTTPServer(("127.0.0.1", 0), srv.Handler)
        self.httpd.store, self.httpd.manager, self.httpd.token = store, ProcessManager(store), "t" * 40
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
    def tearDown(self):
        self.httpd.manager.shutdown(); self.httpd.shutdown(); self.httpd.server_close(); self.tmp.cleanup()
    def call(self, method, path, body=None):
        req = self.urlreq.Request(self.base + path, method=method,
                                  data=self.json.dumps(body or {}).encode() if method != "GET" else None,
                                  headers={"Authorization": "Bearer " + "t" * 40, "Content-Type": "application/json"})
        try:
            with self.urlreq.urlopen(req, timeout=10) as r:
                return r.status, self.json.loads(r.read())
        except self.urlreq.HTTPError as e:
            return e.code, self.json.loads(e.read())
    def test_routes(self):
        pre = f"/api/profiles/{self.pid}/tabs"
        self.assertEqual(self.call("POST", pre, {"url": "about:blank"})[0], 400)   # not running
        self.assertEqual(self.call("POST", f"/api/profiles/{self.pid}/start")[0], 200)
        wait_up(self.httpd.store.get(self.pid))
        code, r = self.call("POST", pre, {"url": "https://example.com/"}); self.assertEqual(code, 201)
        tid = r["id"]
        self.assertEqual(self.call("POST", f"{pre}/{tid}/navigate", {"url": "https://example.net/"})[0], 200)
        self.assertEqual(self.call("POST", f"{pre}/{tid}/reload")[0], 200)
        self.assertEqual(self.call("POST", f"{pre}/{tid}/activate")[0], 200)
        code, r = self.call("GET", pre)
        self.assertEqual(code, 200); self.assertEqual(r["tabs"][0]["url"], "https://example.net/")
        self.assertEqual(self.call("POST", f"{pre}/{tid}/close")[0], 200)
        self.assertEqual(self.call("GET", pre)[1]["tabs"], [])
        self.assertEqual(self.call("POST", f"{pre}/{tid}/bogus")[0], 404)
        self.assertEqual(self.call("POST", f"/api/profiles/{self.pid}/stop")[0], 200)
        self.assertFalse(self.httpd.manager.cdp.connected(self.pid))

if __name__ == "__main__": unittest.main()
