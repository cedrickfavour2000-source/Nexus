import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nexusagent
from nexus import cdp


class ShieldClassify(unittest.TestCase):
    def test_clean_page(self):
        self.assertEqual(nexusagent.classify({"signals": []}), (False, None))

    def test_prefers_strong_signal(self):
        found, p = nexusagent.classify({"signals": [{"provider": "interstitial", "how": "title"},
                                                     {"provider": "hcaptcha", "how": "iframe"}]})
        self.assertTrue(found); self.assertEqual(p, "hcaptcha")

    def test_text_only(self):
        self.assertEqual(nexusagent.classify({"signals": [{"provider": "interstitial", "how": "text"}]}),
                         (True, "interstitial"))


class Emulation(unittest.TestCase):
    def test_accept_language(self):
        self.assertEqual(cdp.accept_language(["en-US", "en", "fr"]), "en-US,en;q=0.9,fr;q=0.8")

    def test_calls(self):
        fp = {"language": "en-NG", "languages": ["en-NG", "en"],
              "viewport": {"width": 390, "height": 844, "device_scale_factor": 3, "mobile": True},
              "color_scheme": "dark"}
        m = dict(cdp.emulation_calls(fp))
        self.assertEqual(m["Emulation.setLocaleOverride"], {"locale": "en-NG"})
        self.assertEqual(m["Emulation.setUserAgentOverride"]["acceptLanguage"], "en-NG,en;q=0.9")
        self.assertEqual(m["Emulation.setDeviceMetricsOverride"]["width"], 390)
        self.assertTrue(m["Emulation.setDeviceMetricsOverride"]["mobile"])
        self.assertIn("Emulation.setEmulatedMedia", m)

    def test_empty(self):
        self.assertEqual(cdp.emulation_calls({}), [])


if __name__ == "__main__":
    unittest.main()
