import unittest
from omega_path_guard import PathGuard

class TestPathGuard(unittest.TestCase):
    def setUp(self):
        self.guard = PathGuard(["docs/manual.md", "assets/icon.png"])

    def test_exact_approval(self):
        self.assertTrue(self.guard.evaluate("docs/manual.md").eligible)
        self.assertFalse(self.guard.evaluate("docs/manual2.md").eligible)

    def test_default_deny(self):
        self.assertEqual(PathGuard().evaluate("docs/manual.md").code, "NOT_APPROVED")

    def test_path_escape(self):
        for path in ("/docs/manual.md", "../docs/manual.md", "docs/../manual.md",
                     "docs//manual.md", "docs/./manual.md", "docs\\manual.md",
                     "c:/docs/manual.md", "//host/share", "docs/manual.md:stream"):
            with self.subTest(path=path):
                self.assertFalse(self.guard.evaluate(path).eligible)

    def test_ambiguous_names(self):
        for path in ("Docs/manual.md", "docs/manual.md.", "docs/manual.md ",
                     "docs/%2e%2e/manual.md", "docs/manu\u0430l.md",
                     "docs/manual\u0000.md", "docs/manual\n.md"):
            with self.subTest(path=path):
                self.assertEqual(self.guard.evaluate(path).code, "INVALID_PATH")

    def test_device_names(self):
        for path in ("con.txt", "aux", "nul.md", "com1.txt", "lpt9.txt"):
            self.assertFalse(self.guard.evaluate(path).eligible)

    def test_sensitive_even_if_requested(self):
        for path in ("secrets/readme.md", "data/token.json", "wallets/file.txt",
                     "assets/cert.pem", "assets/cert.p12", "data/backup.sqlite",
                     "config/api-key.txt", "config/.env", "_key_stage/doc.txt"):
            with self.subTest(path=path):
                self.assertFalse(self.guard.evaluate(path).eligible)
                with self.assertRaisesRegex(ValueError, "^INVALID_APPROVALS$"):
                    PathGuard([path])

    def test_bad_types_and_bounds(self):
        for path in (None, 42, [], b"docs/manual.md", "", "a"*513, "/".join(["a"]*17)):
            self.assertFalse(self.guard.evaluate(path).eligible)

    def test_no_path_in_result(self):
        result = self.guard.evaluate("secret/synthetic-marker.txt")
        self.assertNotIn("synthetic-marker", repr(result))
        self.assertEqual(result.code, "SENSITIVE_NAME")

    def test_approval_snapshot(self):
        paths = ["docs/manual.md"]
        guard = PathGuard(paths)
        paths.append("docs/extra.md")
        self.assertFalse(guard.evaluate("docs/extra.md").eligible)

    def test_bad_approval_configuration(self):
        for approvals in ("docs/manual.md", None, {"docs/manual.md": True}, [None]):
            with self.assertRaisesRegex(ValueError, "^INVALID_APPROVALS$"):
                PathGuard(approvals)

if __name__ == "__main__":
    unittest.main()
