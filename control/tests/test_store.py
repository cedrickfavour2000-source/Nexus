import sys, tempfile, unittest, zipfile, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus.store import ProfileStore

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProfileStore(Path(self.tmp.name))
    def tearDown(self): self.tmp.cleanup()
    def test_independent_profile_roots(self):
        a = self.store.create("Alpha")
        b = self.store.create("Beta")
        self.assertNotEqual(self.store.profile_dir(a["id"]), self.store.profile_dir(b["id"]))
        self.assertTrue((self.store.profile_dir(a["id"])/"Default").exists())
    def test_clone_has_new_identity_and_copies_profile_data(self):
        a = self.store.create("Alpha")
        (self.store.profile_dir(a["id"])/"Default"/"sample").write_text("persisted")
        b = self.store.clone(a["id"], "Alpha clone")
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual((self.store.profile_dir(b["id"])/"Default"/"sample").read_text(), "persisted")
    def test_rejects_bad_geo(self):
        with self.assertRaises(ValueError):
            self.store.create("Bad", {"geolocation":{"latitude":120,"longitude":0,"accuracy_m":10}})
    def test_export_import_roundtrip(self):
        a = self.store.create("Alpha")
        (self.store.profile_dir(a["id"])/"Default"/"x").write_text("ok")
        z = Path(self.tmp.name)/"x.zip"
        self.store.export_profile(a["id"], z)
        b = self.store.import_profile(z, "Imported")
        self.assertEqual((self.store.profile_dir(b["id"])/"Default"/"x").read_text(), "ok")
    def test_rejects_traversal_archive(self):
        z = Path(self.tmp.name)/"bad.zip"
        with zipfile.ZipFile(z,"w") as f:
            f.writestr("../escape", "bad")
        with self.assertRaises(ValueError):
            self.store.import_profile(z)

if __name__ == "__main__": unittest.main()
