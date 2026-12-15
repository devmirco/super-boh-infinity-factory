import unittest
from factory import Ledger
from runtime_session import RuntimeSession

class SessionTests(unittest.TestCase):
    def test_play_pause_resume(self):
        l=Ledger(":memory:")
        try:
            rows=[{"id":"a","depends":[]},{"id":"b","depends":["a"]}]
            s=RuntimeSession(l,rows,{k:lambda:b"x" for k in ("a","b")},
                             {k:lambda x:x==b"x" for k in ("a","b")})
            self.assertEqual(s.tick("w")["outcomes"],[])
            s.command("PLAY",0)
            self.assertEqual(s.tick("w",1)["states"]["a"],"PASS")
            s.command("PAUSED",1)
            self.assertEqual(s.tick("w")["outcomes"],[])
            s.command("PLAY",2)
            self.assertEqual(s.tick("w")["states"]["b"],"PASS")
        finally:
            l.close()
