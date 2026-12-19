import sys, tempfile, unittest, os, stat
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus.store import ProfileStore
from nexus import engine
from nexus.server import ensure_token

class EngineMappingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProfileStore(Path(self.tmp.name))
    def tearDown(self): self.tmp.cleanup()

    def test_default_config_uses_verified_serve_flags(self):
        cfg = self.store.config()["engine"]
        self.assertEqual(cfg["args"][0], "serve")
        self.assertIn("--storage-dir", cfg["args"])
        self.assertEqual(cfg["pinned_ref"], engine.PINNED_REF)

    def test_unique_cdp_ports_and_tokens(self):
        a = self.store.create("A"); b = self.store.create("B")
        self.assertNotEqual(a["cdp_port"], b["cdp_port"])
        self.assertGreaterEqual(len(a["cdp_token"]), 32)
        self.assertNotEqual(a["cdp_token"], b["cdp_token"])

    def test_launch_maps_settings(self):
        p = self.store.create("Lagos", {"timezone": "Africa/Lagos", "seed": 42,
            "geolocation": {"latitude": 6.47, "longitude": 3.6, "accuracy_m": 50},
            "user_agent": "UA/1", "platform": "linux", "identity_index": 2},
            {"stealth": True, "proxy": {"enabled": True, "host": "p.example", "port": 8080}})
        args, env = engine.build_launch(self.store.config()["engine"], p, self.store.profile_dir(p["id"]))
        self.assertIn(str(p["cdp_port"]), args)
        self.assertIn(str(self.store.profile_dir(p["id"]) / "Default"), args)
        self.assertIn("--stealth", args)
        self.assertEqual(args[args.index("--user-agent") + 1], "UA/1")
        self.assertEqual(args[args.index("--platform") + 1], "linux")
        self.assertEqual(env["OBSCURA_TIMEZONE"], "Africa/Lagos")
        self.assertEqual(env["OBSCURA_GEOLOCATION"], "6.47,3.6")
        self.assertEqual(env["OBSCURA_FINGERPRINT_SEED"], "42")
        self.assertEqual(env["OBSCURA_PROFILE"], "2")
        self.assertEqual(env["OBSCURA_PROXY"], "http://p.example:8080")
        self.assertEqual(env["OBSCURA_CDP_TOKEN"], p["cdp_token"])
        rep = engine.settings_report(p)
        self.assertIn("timezone", rep["applied"])
        self.assertIn("viewport", rep["configured_only"])
        self.assertNotIn("viewport", rep["applied"])

    def test_rejects_bad_platform_and_seed(self):
        with self.assertRaises(ValueError): self.store.create("X", {"platform": "android"})
        with self.assertRaises(ValueError): self.store.create("Y", {"seed": -1})

    def test_export_strips_cdp_token(self):
        import zipfile, json
        p = self.store.create("Secret")
        z = Path(self.tmp.name) / "e.zip"
        self.store.export_profile(p["id"], z)
        with zipfile.ZipFile(z) as f:
            meta = json.loads(f.read(f"{p['id']}/profile.json"))
        self.assertNotIn("cdp_token", meta)
        imported = self.store.import_profile(z, "Back")
        self.assertNotEqual(imported["cdp_token"], p["cdp_token"])

    @unittest.skipUnless(os.name == "posix", "posix permissions")
    def test_token_file_created_0600(self):
        root = Path(self.tmp.name)
        tok, created = ensure_token(root)
        self.assertTrue(created)
        self.assertEqual(stat.S_IMODE((root / "control.token").stat().st_mode), 0o600)
        self.assertEqual(ensure_token(root), (tok, False))

if __name__ == "__main__": unittest.main()
