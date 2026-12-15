import unittest
from omega_content_screen import MAX_BYTES, screen

class TestContentScreen(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(screen(b"Example public documentation.").status, "NO_KNOWN_PATTERN")
    def test_json_assignment(self):
        self.assertIn("SECRET_ASSIGNMENT", screen(b'{"api_key":"synthetic-only"}').reason_codes)
    def test_env_assignment(self):
        self.assertIn("SECRET_ASSIGNMENT", screen(b"APP_CLIENT_SECRET = synthetic-only").reason_codes)
    def test_password(self):
        self.assertIn("SECRET_ASSIGNMENT", screen(b"password: fixture").reason_codes)
    def test_private_key_marker(self):
        self.assertIn("PRIVATE_KEY_MARKER", screen(b"-----BEGIN RSA PRIVATE KEY-----").reason_codes)
    def test_bearer(self):
        self.assertIn("BEARER_MARKER", screen(b"Bearer fixture-token-not-real").reason_codes)
    def test_url_userinfo(self):
        self.assertIn("URL_USERINFO", screen(b"https://fixture:synthetic@example.invalid/").reason_codes)
    def test_non_utf8(self):
        self.assertEqual(screen(b"\xff").reason_codes, ("UNSUPPORTED_ENCODING",))
    def test_controls(self):
        self.assertEqual(screen(b"hello\x00world").reason_codes, ("UNSUPPORTED_CONTROL",))
    def test_invalid_input(self):
        self.assertEqual(screen("fixture").reason_codes, ("INVALID_INPUT",))
    def test_bounds(self):
        self.assertEqual(screen(b"").status, "REJECT")
        self.assertEqual(screen(b"a" * (MAX_BYTES + 1)).status, "REJECT")
        self.assertEqual(screen(b"a" * MAX_BYTES).status, "NO_KNOWN_PATTERN")
    def test_no_value_echo(self):
        result = screen(b"password=fixture-unique-value")
        self.assertNotIn("fixture-unique-value", repr(result))
        self.assertEqual(result.status, "REJECT")
    def test_multiple_codes(self):
        result = screen(b"password=fixture\nBearer fixture-not-real")
        self.assertEqual(result.reason_codes, ("SECRET_ASSIGNMENT", "BEARER_MARKER"))
    def test_adversarial_prefixes(self):
        self.assertEqual(screen(b"a." * (MAX_BYTES // 2)).status, "NO_KNOWN_PATTERN")
        self.assertEqual(screen(b"a-" * (MAX_BYTES // 2)).status, "NO_KNOWN_PATTERN")
