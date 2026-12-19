
import sys, tempfile, unittest, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus.store import ProfileStore, atomic_json
from nexus.server import ProcessManager

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = ProfileStore(self.root)
        cfg = self.store.config()
        cfg["engine"] = {"executable": sys.executable, "args": ["-c", "import time; time.sleep(30)"], "environment": {}}
        self.store.save_config(cfg)
        self.profile = self.store.create("Lifecycle")
        self.manager = ProcessManager(self.store)

    def tearDown(self):
        self.manager.shutdown()
        self.tmp.cleanup()

    def test_start_and_stop_profile_process(self):
        result = self.manager.start(self.profile["id"])
        self.assertEqual(result["status"], "running")
        self.assertEqual(self.manager.status(self.profile["id"])["status"], "running")
        with self.assertRaises(RuntimeError):
            self.manager.start(self.profile["id"])
        stopped = self.manager.stop(self.profile["id"])
        self.assertEqual(stopped["status"], "stopped")
        self.assertEqual(self.manager.status(self.profile["id"])["status"], "stopped")

if __name__ == "__main__":
    unittest.main()
