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
        self.assertEqual(tabs[0]["id"], "T1")
        with self.assertRaises(OSError):
            cdp.list_targets(p["cdp_port"], "wrong-token")

if __name__ == "__main__": unittest.main()
